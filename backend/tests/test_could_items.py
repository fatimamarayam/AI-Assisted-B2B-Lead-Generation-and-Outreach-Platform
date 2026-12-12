"""FR-M02-02 profile pre-fill and FR-M02-05 own LLM API key."""
from app.core.db import SessionLocal
from app.gateway import llm as gw
from app.main import app
from app.modules.auth.models import Workspace
from app.modules.profile.prefill import ProfileSuggestion
from app.modules.profile.router import get_prefill_tools
from tests.conftest import register

PAGES = {"https://nexasoft-demo.com": "NexaSoft builds hospital software in Dubai.",
         "https://nexasoft-demo.com/about": "About NexaSoft: founded in Dubai, UAE."}


def test_prefill_suggests_but_does_not_save(client):
    seen = []

    def llm(prompt):
        seen.append(prompt)
        return ProfileSuggestion(company_name="NexaSoft", industry="Healthcare software", headquarters="Dubai, UAE",
                                 services=["HIS", "Telemedicine", "Analytics", "a", "b", "c", "d"])
    app.dependency_overrides[get_prefill_tools] = lambda: (PAGES.get, llm)
    try:
        h = register(client)
        r = client.post("/api/v1/profile/prefill", headers=h, json={"website": "nexasoft-demo.com/home"}).json()
        assert r["suggestion"]["company_name"] == "NexaSoft" and len(r["suggestion"]["services"]) == 6
        assert r["sources"] == ["https://nexasoft-demo.com", "https://nexasoft-demo.com/about"]
        assert "founded in Dubai" in seen[0]
        assert client.get("/api/v1/profile", headers=h).json().get("company_name", "") != "NexaSoft"  # nothing saved
        app.dependency_overrides[get_prefill_tools] = lambda: (lambda u: None, llm)
        r = client.post("/api/v1/profile/prefill", headers=h, json={"website": "down.example.com"}).json()
        assert r["suggestion"] is None
    finally:
        app.dependency_overrides.clear()


def test_own_llm_key_is_encrypted_masked_and_used(client):
    h = register(client)
    assert client.put("/api/v1/settings/llm", headers=h, json={"provider": "groq"}).status_code == 422  # key needed
    r = client.put("/api/v1/settings/llm", headers=h, json={"provider": "groq", "api_key": "gsk_test_1234567890abcd"}).json()
    assert r["key_set"] and r["key_hint"] == "...abcd" and "gsk_test" not in str(r)
    ws_id = client.get("/api/v1/me", headers=h).json()["workspace_id"]
    db = SessionLocal()
    ws = db.get(Workspace, ws_id)
    assert "gsk_test" not in (ws.llm_api_key_enc or "")  # stored encrypted
    db.close()
    with gw.use_workspace_llm(ws_id) as cfg:
        assert cfg["model"] == "llama-3.3-70b-versatile" and cfg["api_key"] == "gsk_test_1234567890abcd"
        m = gw.chat_model("write")
        assert type(m).__name__ == "ChatOpenAI" and "groq" in str(m.openai_api_base)
    assert type(gw.chat_model("write")).__name__ == "ChatOllama"  # outside the block: local model
    r = client.put("/api/v1/settings/llm", headers=h, json={"provider": "groq", "model": "llama-3.1-8b-instant"}).json()
    assert r["key_set"] and r["model"] == "llama-3.1-8b-instant"  # key kept when left empty
    r = client.put("/api/v1/settings/llm", headers=h, json={"provider": None}).json()
    assert r["provider"] is None and not r["key_set"]
