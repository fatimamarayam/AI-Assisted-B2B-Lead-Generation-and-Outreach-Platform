"""Hunter-style contacts: verifier, finder, domain search, and invalid emails never sent."""
from app.main import app
from app.modules.contacts import email_tools as et
from app.modules.contacts.router import get_email_tools
from tests.conftest import register

MX = lambda d: ["mx.test"] if d in ("hosp.ae", "gmail.com") else []


def probe_for(valid: set[str], accept_all=False):
    return lambda host, email: 250 if (accept_all or email in valid) else 550


def test_verifier_statuses():
    v = lambda e, **k: et.verify_email(e, MX, k.get("probe", probe_for({"sara.malik@hosp.ae"})))["status"]
    assert v("not-an-email") == "invalid"
    assert v("a@mailinator.com") == "disposable"
    assert v("x@nodomain.zz") == "invalid"  # no MX
    assert v("sara.malik@hosp.ae") == "valid"
    assert v("nobody@hosp.ae") == "invalid"
    assert v("anyone@hosp.ae", probe=probe_for(set(), accept_all=True)) == "accept_all"
    assert v("sara@hosp.ae", probe=lambda h, e: None) == "unknown"  # port 25 blocked: never claim valid


def test_finder_patterns():
    assert et.split_name("Dr. Raza Siddiqui") == ("raza", "siddiqui")
    r = et.find_email("Dr. Sara Malik", "hosp.ae", None, MX, probe_for({"smalik@hosp.ae"}))
    assert r["email"] == "smalik@hosp.ae" and r["status"] == "valid"
    # the company pattern learnt from its website comes first
    assert et.detect_pattern(["john.doe@hosp.ae"], "hosp.ae", {"john.doe@hosp.ae": "John Doe"}) == "{first}.{last}"
    r = et.find_email("Sara Malik", "hosp.ae", "{first}.{last}", MX, lambda h, e: None)
    assert r["email"] == "sara.malik@hosp.ae" and r["status"] == "unknown" and r["confidence"] == 75


def test_emails_in_html():
    html = '<a href="mailto:info@hosp.ae">x</a> ceo [at] other.com <img src="logo@2x.png"> HR: Jobs@Hosp.ae'
    assert et.emails_in_html(html, "hosp.ae") == ["info@hosp.ae", "jobs@hosp.ae"]
    assert et.is_generic("info@hosp.ae") and not et.is_generic("sara.malik@hosp.ae")


class FakeTools:
    mx = staticmethod(MX)
    probe = staticmethod(probe_for({"sara.malik@hosp.ae", "info@hosp.ae", "ali.khan@hosp.ae"}))

    @staticmethod
    def html(url):
        return '<p>Contact <a href="mailto:info@hosp.ae">info@hosp.ae</a>, Ali: ali.khan@hosp.ae</p>' \
            if url.endswith("/contact") else None


def test_contact_api_and_invalid_email_blocked(client):
    app.dependency_overrides[get_email_tools] = lambda: FakeTools()
    try:
        h = register(client)
        lead = client.post("/api/v1/leads", headers=h, json={"name": "Hosp", "website": "hosp.ae"}).json()
        found = client.post(f"/api/v1/leads/{lead['id']}/domain-search", headers=h).json()
        assert {c["email"] for c in found} == {"info@hosp.ae", "ali.khan@hosp.ae"}
        assert next(c for c in found if c["email"] == "info@hosp.ae")["email_type"] == "generic"
        c = client.post(f"/api/v1/leads/{lead['id']}/contacts/find", headers=h,
                        json={"name": "Sara Malik", "title": "CEO"}).json()
        assert c["email"] == "sara.malik@hosp.ae" and c["email_status"] == "valid"  # pattern learnt from ali.khan@
        bad = client.post(f"/api/v1/leads/{lead['id']}/contacts", headers=h,
                          json={"name": "Old", "email": "old.person@hosp.ae"}).json()
        assert bad["email_status"] == "invalid"
        contacts = client.get(f"/api/v1/leads/{lead['id']}/contacts", headers=h).json()
        assert contacts[-1]["email_type"] == "generic"
        assert client.post("/api/v1/emails/verify", headers=h, json={"email": "a@mailinator.com"}).json()["status"] == "disposable"
        other = register(client, "x@other.example.com", "Other")
        assert client.get(f"/api/v1/leads/{lead['id']}/contacts", headers=other).status_code == 404
        assert client.delete(f"/api/v1/contacts/{bad['id']}", headers=other).status_code == 404
    finally:
        app.dependency_overrides.pop(get_email_tools, None)


def test_queue_blocks_invalid_address():
    from app.core.db import SessionLocal
    from app.modules.campaigns.models import MailSettings, Message
    from app.modules.campaigns.service import process_queue
    from app.modules.contacts.models import Contact
    from app.modules.leads.models import Company
    with SessionLocal() as db:
        co = Company(workspace_id="w1", name="H")
        db.add(co)
        db.flush()
        db.add(MailSettings(workspace_id="w1", host="h", sender_name="S", sender_email="a@b.c"))
        db.add(Contact(workspace_id="w1", company_id=co.id, email="gone@hosp.ae", email_status="invalid"))
        db.add(Message(workspace_id="w1", company_id=co.id, to_email="gone@hosp.ae", subject="s", body="b",
                       status="Queued", direction="out", idempotency_key="k-gone"))
        db.commit()
        sent = []
        r = process_queue(db, "w1", sender=lambda *a: sent.append(a) or "id", sleep=lambda s: None)
        assert r["blocked"] == 1 and not sent
