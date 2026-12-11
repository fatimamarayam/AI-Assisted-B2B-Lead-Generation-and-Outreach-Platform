"""Startup clean-up: jobs run inside the server process, so after a restart nothing is still running them.
Without this, a draft or job stays 'Generating' / 'Running' forever (laptop demo prep, Dec 12)."""
from sqlalchemy import select, update
from sqlalchemy.orm import Session

INTERRUPTED = "Interrupted: the server was restarted. Run it again."


def recover_interrupted(db: Session) -> int:
    from app.modules.outreach.models import EmailDraft
    from app.modules.research.models import Job

    n = 0
    for d in db.scalars(select(EmailDraft).where(EmailDraft.status == "Generating")):
        d.status, d.error = "Failed", INTERRUPTED
        n += 1
    n += db.execute(update(Job).where(Job.status.in_(["Queued", "Running"]))
                    .values(status="Failed")).rowcount or 0
    db.commit()
    return n
