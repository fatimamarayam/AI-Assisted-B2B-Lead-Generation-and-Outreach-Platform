"""An SMTP policy refusal (blocklisted sender IP) is not 'mailbox does not exist' (lab test, 20 Dec)."""
from app.modules.contacts.email_tools import rcpt_meaning


def test_policy_refusal_is_unknown_not_invalid():
    spamhaus = "5.7.1 Service unavailable, Client host [121.52.153.77] blocked using Spamhaus."
    assert rcpt_meaning(550, spamhaus) is None
    assert rcpt_meaning(550, "5.1.1 The email account that you tried to reach does not exist") == 550
    assert rcpt_meaning(250, "2.1.5 OK") == 250


def test_leads_list_has_best_contact_and_csv_export(client):
    from app.main import app
    from app.modules.contacts.router import get_email_tools
    from tests.conftest import register

    class Offline:  # no real DNS/SMTP in tests: every mailbox at rakhospital.com exists
        mx = staticmethod(lambda d: ["mx.test"])
        probe = staticmethod(lambda host, email: 250 if "zzz" not in email and len(email.split("@")[0]) < 14 else 550)
        html = staticmethod(lambda url: None)

    app.dependency_overrides[get_email_tools] = lambda: Offline()
    try:
        _best_contact_flow(client, register(client))
    finally:
        app.dependency_overrides.pop(get_email_tools, None)


def _best_contact_flow(client, h):
    lead = client.post("/api/v1/leads", json={"name": "RAK Hospital", "website": "rakhospital.com"}, headers=h).json()
    for email in ("info@rakhospital.com", "raza.siddiqui@rakhospital.com"):
        r = client.post(f"/api/v1/leads/{lead['id']}/contacts", json={"name": "Raza" if "raza" in email else "", "email": email}, headers=h)
        assert r.status_code == 201, r.text
    row = next(l for l in client.get("/api/v1/leads", headers=h).json() if l["id"] == lead["id"])
    assert row["best_email"] == "raza.siddiqui@rakhospital.com"  # personal before generic
    csv_text = client.get("/api/v1/contacts/export.csv", headers=h).text
    assert csv_text.splitlines()[0].startswith("Company,Domain,Name") and "raza.siddiqui@rakhospital.com" in csv_text
