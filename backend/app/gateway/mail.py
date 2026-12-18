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
    try:
        if port == 465:  # implicit TLS (SSL), e.g. smtp.gmail.com:465
            s = smtplib.SMTP_SSL(host, port, timeout=30)
        else:
            s = smtplib.SMTP(host, port, timeout=30)
        with s:
            if use_tls and port != 465:
                s.starttls()
            if username:
                s.login(username, password)
            s.send_message(msg)
    except smtplib.SMTPAuthenticationError as e:
        if "gmail" in host.lower():
            raise RuntimeError("Gmail refused the login. Use a 16-letter App Password (Google Account > Security > "
                               "App passwords), not the normal Gmail password.") from e
        raise
    return msg["Message-ID"]


def is_sandbox(host: str) -> bool:
    """Test servers such as the Mailtrap sandbox catch every email; nothing reaches a real inbox."""
    return "sandbox" in (host or "").lower() or (host or "").lower() in ("localhost", "127.0.0.1")
