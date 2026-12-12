"""Pentest-style check (NFR-SEC-04): a user of workspace B can never read or change workspace A's data by
guessing ids. Every id-bearing endpoint is called with B's token and A's ids."""
from sqlalchemy import select

from app.core.db import SessionLocal
from app.modules.research.models import Fact, Job
from tests.conftest import register
from tests.test_sending import approved_draft


def test_other_workspace_ids_are_never_reachable(client):
    ha, lead, d = approved_draft(client)
    icps = client.get("/api/v1/icps", headers=ha).json()
    icp = icps[0] if icps else client.post("/api/v1/icps/from-template/uae-healthcare", headers=ha).json()
    camp = client.post("/api/v1/campaigns", headers=ha, json={"name": "A"}).json()
    client.post(f"/api/v1/leads/{lead['id']}/facts", headers=ha,
                json={"field": "city", "value": "Dubai", "quote": "In Dubai.", "source_url": "https://a.example.com"})
    db = SessionLocal()
    fact = db.scalar(select(Fact))
    job = Job(workspace_id=fact.workspace_id, type="research", status="Done")
    db.add(job)
    db.commit()
    fid, jid = fact.id, job.id
    db.close()

    hb = register(client, email="eve@attacker.example.com", ws="Attacker")
    L, D, I = lead["id"], d["id"], icp["id"]
    calls = [
        ("get", f"/api/v1/leads/{L}", None), ("get", f"/api/v1/leads/{L}/facts", None),
        ("get", f"/api/v1/leads/{L}/messages", None), ("get", f"/api/v1/leads/{L}/score?icp_id={I}", None),
        ("get", f"/api/v1/drafts/{D}", None), ("get", f"/api/v1/icps/{I}", None), ("get", f"/api/v1/jobs/{jid}", None),
        ("put", f"/api/v1/drafts/{D}", {"subject": "x", "body": "y " * 40}),
        ("put", f"/api/v1/icps/{I}", {"name": "pwned", "attributes": []}),
        ("post", f"/api/v1/drafts/{D}/approve", None), ("post", f"/api/v1/drafts/{D}/reject", {"reason": "x"}),
        ("post", f"/api/v1/drafts/{D}/regenerate", {}),
        ("post", f"/api/v1/drafts/{D}/send", {"to_email": "x@example.com"}),
        ("post", f"/api/v1/leads/{L}/facts", {"field": "city", "value": "X", "quote": "X", "source_url": "https://x.example.com"}),
        ("post", f"/api/v1/leads/{L}/replies", {"text": "yes"}),
        ("post", f"/api/v1/campaigns/{camp['id']}/leads", {"lead_ids": [L]}),
        ("delete", f"/api/v1/leads/{L}/facts/{fid}", None), ("delete", f"/api/v1/campaigns/{camp['id']}/leads/{L}", None),
        ("delete", f"/api/v1/icps/{I}", None), ("delete", f"/api/v1/leads/{L}", None),
    ]
    for method, url, body in calls:
        r = getattr(client, method)(url, headers=hb, **({"json": body} if body is not None else {}))
        leaked = r.status_code < 300 and not (method == "get" and r.json() == [])  # an empty scoped list is fine
        assert not leaked and r.status_code != 500, f"{method.upper()} {url} -> {r.status_code} {r.text[:120]}"
    # B's lists show nothing of A, and A's data is unchanged
    assert client.get("/api/v1/leads", headers=hb).json() == []
    assert client.get("/api/v1/drafts", headers=hb).json() == []
    assert client.get(f"/api/v1/leads/{L}", headers=ha).status_code == 200
    assert client.get(f"/api/v1/icps/{I}", headers=ha).json()["name"] != "pwned"


def test_requests_without_or_with_forged_token_are_rejected(client):
    assert client.get("/api/v1/leads").status_code == 401
    forged = {"Authorization": "Bearer eyJhbGciOiJub25lIn0.eyJzdWIiOiJ4In0."}  # alg=none token
    assert client.get("/api/v1/leads", headers=forged).status_code == 401


def test_ssrf_guard_blocks_local_network():
    from app.gateway.web import is_blocked
    for url in ["http://localhost:11434/api/tags", "http://127.0.0.1/", "http://169.254.169.254/latest/meta-data",
                "http://192.168.1.1/", "http://10.0.0.5/admin", "http://[::1]/", "https://www.linkedin.com/company/x"]:
        assert is_blocked(url), url


def test_csv_export_neutralises_formulas(client):
    h = register(client)
    client.post("/api/v1/leads", headers=h, json={"name": "=HYPERLINK(\"http://evil\")"})
    text = client.get("/api/v1/leads-export.csv", headers=h).text
    assert "'=HYPERLINK" in text


def test_security_headers_and_upload_limit(client):
    h = register(client)
    r = client.get("/api/v1/leads", headers=h)
    assert r.headers["X-Frame-Options"] == "DENY" and r.headers["X-Content-Type-Options"] == "nosniff"
    big = b"name\n" + b"x" * (5 * 1024 * 1024 + 10)
    r = client.post("/api/v1/leads/import", headers=h, files={"file": ("big.csv", big, "text/csv")})
    assert r.status_code == 413


def test_default_jwt_secret_is_never_used(monkeypatch):
    from app.core import config
    monkeypatch.setenv("JWT_SECRET", config.DEFAULT_JWT_SECRET)
    config.get_settings.cache_clear()
    try:
        assert config.get_settings().jwt_secret != config.DEFAULT_JWT_SECRET
    finally:
        monkeypatch.delenv("JWT_SECRET")
        monkeypatch.setenv("JWT_SECRET", "test-secret")
        config.get_settings.cache_clear()


def test_secrets_saved_under_the_old_default_key_still_decrypt():
    from app.core import crypto
    from app.core.config import DEFAULT_JWT_SECRET
    old = crypto._fernet(DEFAULT_JWT_SECRET).encrypt(b"smtp-pass").decode()
    assert crypto.decrypt(old) == "smtp-pass" and crypto.decrypt(crypto.encrypt("x")) == "x"
