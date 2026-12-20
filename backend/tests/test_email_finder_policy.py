"""An SMTP policy refusal (blocklisted sender IP) is not 'mailbox does not exist' (lab test, 20 Dec)."""
from app.modules.contacts.email_tools import rcpt_meaning


def test_policy_refusal_is_unknown_not_invalid():
    spamhaus = "5.7.1 Service unavailable, Client host [121.52.153.77] blocked using Spamhaus."
    assert rcpt_meaning(550, spamhaus) is None
    assert rcpt_meaning(550, "5.1.1 The email account that you tried to reach does not exist") == 550
    assert rcpt_meaning(250, "2.1.5 OK") == 250
