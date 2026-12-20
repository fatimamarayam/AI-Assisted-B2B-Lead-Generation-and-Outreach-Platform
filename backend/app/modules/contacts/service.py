"""Contact helpers shared by the leads list, sending and CSV export."""
from sqlalchemy import select

from app.modules.contacts.models import Contact

_STATUS_RANK = {"valid": 0, "webmail": 1, "accept_all": 2, "unknown": 3, "unverified": 4}


def contact_rank(c: Contact) -> tuple:
    """Lower is better: personal before generic, then by verification status, then by confidence."""
    return (c.email_type != "personal", _STATUS_RANK.get(c.email_status, 5), -(c.confidence or 0))


def best_contacts(db, company_ids: list[str]) -> dict[str, Contact]:
    """Best sendable contact per company (never invalid or disposable)."""
    if not company_ids:
        return {}
    out: dict[str, Contact] = {}
    for c in db.scalars(select(Contact).where(Contact.company_id.in_(company_ids), Contact.email != "",
                                              Contact.email_status.not_in(("invalid", "disposable")))):
        if c.company_id not in out or contact_rank(c) < contact_rank(out[c.company_id]):
            out[c.company_id] = c
    return out
