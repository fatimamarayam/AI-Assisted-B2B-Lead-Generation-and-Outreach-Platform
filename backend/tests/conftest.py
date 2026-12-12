import os

os.environ["DATABASE_URL"] = "sqlite:///./test_leadora.db"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["RUN_SCHEDULER"] = "false"
os.environ["SEND_GAP_SECONDS"] = "0"
os.environ["DISCOVER_PAUSE"] = "0"
os.environ["SEMANTIC_SCORING"] = "false"  # no Ollama in tests; test_sprint5 turns it on with a fake embedder

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def client():
    return TestClient(app)


def register(client, email="sara@nexasoft.example.com", ws="NexaSoft"):
    r = client.post("/api/v1/auth/register", json={
        "name": "Sara Malik", "email": email, "password": "Secure123", "workspace_name": ws})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
