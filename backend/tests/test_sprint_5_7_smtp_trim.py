"""Pasted SMTP values are trimmed: a leading space in the Mailtrap username made every login fail (lab PC, Dec 11)."""
from app.modules.campaigns.router import SmtpIn


def test_smtp_fields_are_trimmed():
    s = SmtpIn(host=" sandbox.smtp.mailtrap.io ", username=" b452004f39d6e4", password="abc123 ",
               sender_name="Sara", sender_email="sara@example.com")
    assert s.host == "sandbox.smtp.mailtrap.io"
    assert s.username == "b452004f39d6e4"
    assert s.password == "abc123"
