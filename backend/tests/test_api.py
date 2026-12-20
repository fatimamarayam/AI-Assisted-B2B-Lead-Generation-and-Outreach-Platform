"""API tests: auth (FR-M01), tenant isolation (NFR-SEC-04), ICP (FR-M03), leads and score."""
from tests.conftest import register


def test_register_login_me(client):
    h = register(client)
    me = client.get("/api/v1/me", headers=h).json()
    assert me["role"] == "admin" and me["workspace_name"] == "NexaSoft"
    r = client.post("/api/v1/auth/login", json={"email": "sara@nexasoft.example.com", "password": "Secure123"})
    assert r.status_code == 200


def test_weak_password_and_duplicate_email_rejected(client):
    r = client.post("/api/v1/auth/register", json={
        "name": "A", "email": "a@b.example.com", "password": "short", "workspace_name": "W"})
    assert r.status_code == 422
    register(client)
    r = client.post("/api/v1/auth/register", json={
        "name": "A", "email": "sara@nexasoft.example.com", "password": "Secure123", "workspace_name": "W"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "EMAIL_TAKEN"


def test_lockout_after_five_failures(client):
    register(client)
    bad = {"email": "sara@nexasoft.example.com", "password": "Wrong1234"}
    for _ in range(5):
        assert client.post("/api/v1/auth/login", json=bad).status_code == 401
    good = {"email": "sara@nexasoft.example.com", "password": "Secure123"}
    assert client.post("/api/v1/auth/login", json=good).status_code == 429


def test_requires_auth(client):
    assert client.get("/api/v1/leads").status_code == 401


def test_icp_from_template_and_versioning(client):
    h = register(client)
    icp = client.post("/api/v1/icps/from-template/uae-healthcare", headers=h).json()
    assert icp["version"] == 1
    body = {k: icp[k] for k in ("name", "description", "is_default", "attributes", "exclusions", "needs_text")}
    body["attributes"][0]["weight"] = 10
    updated = client.put(f"/api/v1/icps/{icp['id']}", json=body, headers=h).json()
    assert updated["version"] == 2


def test_icp_weight_out_of_range_rejected(client):
    h = register(client)
    r = client.post("/api/v1/icps", headers=h, json={
        "name": "X", "attributes": [{"field": "industry", "kind": "categorical", "weight": 11}]})
    assert r.status_code == 422


def test_duplicate_domain_rejected(client):
    h = register(client)
    client.post("/api/v1/leads", headers=h, json={"name": "RAK Hospital", "website": "https://www.rakhospital.com/about"})
    r = client.post("/api/v1/leads", headers=h, json={"name": "RAK Hosp", "website": "rakhospital.com"})
    assert r.status_code == 409


def test_score_endpoint(client):
    h = register(client)
    icp = client.post("/api/v1/icps/from-template/uae-healthcare", headers=h).json()
    lead = client.post("/api/v1/leads", headers=h, json={
        "name": "Example Hospital", "website": "example-hospital.test", "industry": "Hospital",
        "country": "UAE", "city": "Dubai", "employees": 1200, "ownership": "Private",
        "beds": 250, "revenue_usd": 60_000_000, "tech_signals": ["Legacy HIS", "New facility"]}).json()
    s = client.get(f"/api/v1/leads/{lead['id']}/score", params={"icp_id": icp["id"]}, headers=h).json()
    assert s["tier"] == "Hot"
    assert 0 <= s["fit_score"] <= 100
    assert s["reasons"]


def test_tenant_isolation(client):
    h1 = register(client, "a@one.example.com", "One")
    h2 = register(client, "b@two.example.com", "Two")
    lead = client.post("/api/v1/leads", headers=h1, json={"name": "Secret Lead"}).json()
    icp = client.post("/api/v1/icps/from-template/uae-healthcare", headers=h1).json()
    assert client.get(f"/api/v1/leads/{lead['id']}", headers=h2).status_code == 404
    assert client.get(f"/api/v1/icps/{icp['id']}", headers=h2).status_code == 404
    assert client.get("/api/v1/leads", headers=h2).json() == []
    assert client.get(f"/api/v1/leads/{lead['id']}/score", params={"icp_id": icp["id"]}, headers=h2).status_code == 404


def test_delete_lead_removes_it_and_is_tenant_scoped(client):
    from tests.conftest import register
    a = register(client, "del-a@example.com")
    b = register(client, "del-b@example.com")
    lead = client.post("/api/v1/leads", json={"name": "Delete Me Clinic", "website": "deleteme.example"}, headers=a).json()
    assert client.delete(f"/api/v1/leads/{lead['id']}", headers=b).status_code == 404  # other workspace
    assert client.delete(f"/api/v1/leads/{lead['id']}", headers=a).status_code == 204
    assert client.get(f"/api/v1/leads/{lead['id']}", headers=a).status_code == 404
    # the same website can be added again afterwards
    assert client.post("/api/v1/leads", json={"name": "Delete Me Clinic", "website": "deleteme.example"}, headers=a).status_code == 201


def test_only_one_default_icp(client):
    from tests.conftest import register
    h = register(client, "icp-default@example.com")
    body = {"name": "A", "is_default": True,
            "attributes": [{"field": "industry", "kind": "categorical", "weight": 5, "values": ["Hospital"]}]}
    a = client.post("/api/v1/icps", json=body, headers=h).json()
    b = client.post("/api/v1/icps", json={**body, "name": "B"}, headers=h).json()
    icps = {i["id"]: i for i in client.get("/api/v1/icps", headers=h).json()}
    assert icps[b["id"]]["is_default"] and not icps[a["id"]]["is_default"]
    r = client.put(f"/api/v1/icps/{a['id']}", json={**body, "name": "A2"}, headers=h).json()
    assert r["version"] == 2
    icps = {i["id"]: i for i in client.get("/api/v1/icps", headers=h).json()}
    assert icps[a["id"]]["is_default"] and not icps[b["id"]]["is_default"]
