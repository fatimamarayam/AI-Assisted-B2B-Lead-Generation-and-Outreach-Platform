"""Supervisor feedback 18 Dec: complete campaigns (progress, send now, pause, retry) and real email settings."""
from app.gateway.mail import is_sandbox
from app.main import app
from tests.test_sending import SMTP, TO, FakeSMTP, approved_draft, process


def test_campaign_progress_send_pause_and_retry(client):
    try:
        h, lead, d = approved_draft(client)
        client.put("/api/v1/settings/smtp", headers=h, json=SMTP)
        c = client.post("/api/v1/campaigns", headers=h, json={"name": "UAE hospitals"}).json()
        client.post(f"/api/v1/campaigns/{c['id']}/leads", headers=h, json={"lead_ids": [lead["id"]]})
        p = client.get(f"/api/v1/campaigns/{c['id']}/progress", headers=h).json()
        assert p["rows"][0]["stage"] == "Approved" and p["counts"]["Approved"] == 1

        # paused: cannot send, and queued emails wait
        client.patch(f"/api/v1/campaigns/{c['id']}", headers=h, json={"status": "Paused"})
        r = client.post(f"/api/v1/campaigns/{c['id']}/send", headers=h, json={"recipients": {lead["id"]: TO}})
        assert r.status_code == 409
        client.patch(f"/api/v1/campaigns/{c['id']}", headers=h, json={"status": "Active"})
        r = client.post(f"/api/v1/campaigns/{c['id']}/send", headers=h, json={"recipients": {lead["id"]: TO}}).json()
        assert r["queued"] == 1 and not r["skipped"]
        client.patch(f"/api/v1/campaigns/{c['id']}", headers=h, json={"status": "Paused"})
        assert process(client, h, FakeSMTP())["sent"] == 0
        client.patch(f"/api/v1/campaigns/{c['id']}", headers=h, json={"status": "Active"})

        # fails three times, then retry after fixing settings
        for _ in range(3):
            process(client, h, FakeSMTP(fail=True))
        p = client.get(f"/api/v1/campaigns/{c['id']}/progress", headers=h).json()
        row = p["rows"][0]
        assert row["stage"] == "Failed" and row["to_email"] == TO
        assert client.post(f"/api/v1/messages/{row['message_id']}/retry", headers=h).status_code == 200
        ok = FakeSMTP()
        assert process(client, h, ok)["sent"] == 1 and ok.sent[0][0] == TO
        assert client.get(f"/api/v1/campaigns/{c['id']}/progress", headers=h).json()["counts"]["Sent"] == 1
        # a lead outside the campaign is skipped
        r = client.post(f"/api/v1/campaigns/{c['id']}/send", headers=h, json={"recipients": {"nope": TO}}).json()
        assert r["queued"] == 0 and r["skipped"][0]["reason"] == "not in this campaign"
    finally:
        app.dependency_overrides.clear()


def test_sandbox_server_is_flagged(client):
    try:
        h, _, _ = approved_draft(client)
        assert client.put("/api/v1/settings/smtp", headers=h, json=SMTP).json()["sandbox"] is True
        gmail = {**SMTP, "host": "smtp.gmail.com"}
        assert client.put("/api/v1/settings/smtp", headers=h, json=gmail).json()["sandbox"] is False
    finally:
        app.dependency_overrides.clear()
    assert is_sandbox("sandbox.smtp.mailtrap.io") and not is_sandbox("smtp.gmail.com")


def test_dashboard_lists_each_lead_score(client):
    try:
        h, lead, _ = approved_draft(client)
        st = client.get("/api/v1/dashboard/stats", headers=h).json()
        if st["icp_id"]:
            assert st["leads"][0]["id"] == lead["id"] and {"fit_score", "tier", "name"} <= set(st["leads"][0])
        assert st["leads"] == sorted(st["leads"], key=lambda x: -x["fit_score"])
    finally:
        app.dependency_overrides.clear()
