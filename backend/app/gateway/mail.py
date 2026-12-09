"""L2 mail gateway: sends one email through the workspace's SMTP server (SI-06)."""
import smtplib
from email.message import EmailMessage
from email.utils import formataddr, make_msgid


def send_smtp(host: str, port: int, username: str, password: str, use_tls: bool,
              sender_name: str, sender_email: str, to_email: str, subject: str, body: str,
              message_id: str | None = None) -> str:
    msg = EmailMessage()
    msg["From"] = formataddr((sender_name, sender_email))
    msg["To"] = to_email
    msg["Subject"] = subject
    msg["Message-ID"] = message_id or make_msgid(domain=sender_email.split("@")[-1])
    msg.set_content(body)
    with smtplib.SMTP(host, port, timeout=30) as s:
        if use_tls:
            s.starttls()
        if username:
            s.login(username, password)
        s.send_message(msg)
    return msg["Message-ID"]
