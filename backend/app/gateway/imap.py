"""L2 mail gateway: reads new emails from the workspace's mailbox over IMAP (Sprint 5.8, FR-M09-01).

The mailbox is opened read-only, so Leadora never marks mail as read, moves or deletes anything.
"""
import email
import imaplib
import re
from dataclasses import dataclass, field
from email.header import decode_header, make_header
from email.message import Message
from email.utils import parseaddr


@dataclass
class Incoming:
    uid: int
    from_email: str
    subject: str
    message_id: str
    in_reply_to: str = ""
    references: list[str] = field(default_factory=list)
    text: str = ""


def _header(msg: Message, name: str) -> str:
    raw = msg.get(name)
    if not raw:
        return ""
    try:
        return str(make_header(decode_header(raw))).strip()
    except Exception:
        return str(raw).strip()


def _plain_text(msg: Message) -> str:
    parts = msg.walk() if msg.is_multipart() else [msg]
    html = ""
    for p in parts:
        if p.get_content_maintype() == "multipart" or p.get("Content-Disposition", "").startswith("attachment"):
            continue
        try:
            payload = p.get_payload(decode=True) or b""
            text = payload.decode(p.get_content_charset() or "utf-8", errors="replace")
        except Exception:
            continue
        if p.get_content_type() == "text/plain":
            return text
        if p.get_content_type() == "text/html" and not html:
            html = re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style).*?</\1>", " ", text))
    return re.sub(r"[ \t]+", " ", html)


_QUOTE_START = re.compile(r"^\s*(On .{5,200} wrote:|-----\s*Original Message\s*-----|From:\s.+|Sent from my )", re.I)


def reply_text(body: str) -> str:
    """Only the new part of a reply: stop at the quoted original ('On ... wrote:', '> ...')."""
    out = []
    for line in (body or "").replace("\r\n", "\n").split("\n"):
        if _QUOTE_START.match(line):
            break
        if line.lstrip().startswith(">"):
            continue
        out.append(line)
    return "\n".join(out).strip()[:20000]


def parse(uid: int, raw: bytes) -> Incoming:
    msg = email.message_from_bytes(raw)
    refs = re.findall(r"<[^>]+>", _header(msg, "References"))
    return Incoming(uid=uid, from_email=parseaddr(_header(msg, "From"))[1].lower(), subject=_header(msg, "Subject"),
                    message_id=_header(msg, "Message-ID"), in_reply_to=_header(msg, "In-Reply-To"),
                    references=refs, text=reply_text(_plain_text(msg)))


def fetch_new(host: str, port: int, username: str, password: str, after_uid: int = 0,
              folder: str = "INBOX", limit: int = 50) -> list[Incoming]:
    """Emails in the folder with a UID above after_uid (oldest first, at most `limit`)."""
    with imaplib.IMAP4_SSL(host, port, timeout=30) as m:
        m.login(username, password)
        m.select(folder, readonly=True)
        _, data = m.uid("search", None, f"UID {after_uid + 1}:*")
        uids = sorted(int(u) for u in (data[0] or b"").split() if int(u) > after_uid)[:limit]
        out = []
        for uid in uids:
            _, parts = m.uid("fetch", str(uid), "(BODY.PEEK[])")
            raw = next((p[1] for p in parts if isinstance(p, tuple)), None)
            if raw:
                out.append(parse(uid, raw))
        return out
