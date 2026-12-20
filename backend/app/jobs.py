"""Background scheduler (APScheduler): sends queued emails every minute for every workspace."""
import logging

from sqlalchemy import select

from app.core.db import SessionLocal

log = logging.getLogger("leadora.jobs")


def send_all_queues() -> None:
    from app.modules.campaigns.models import Message
    from app.modules.campaigns.service import process_queue

    db = SessionLocal()
    try:
        for ws in db.scalars(select(Message.workspace_id).where(Message.status == "Queued").distinct()):
            try:
                process_queue(db, ws)
            except Exception:
                log.exception("send queue failed for workspace %s", ws)
    finally:
        db.close()


def read_all_inboxes() -> None:
    """Sprint 5.8: replies arrive by themselves; every workspace with IMAP on is read every 5 minutes."""
    from app.modules.replies.service import check_all_inboxes

    db = SessionLocal()
    try:
        check_all_inboxes(db)
    except Exception:
        log.exception("inbox check failed")
    finally:
        db.close()


def draft_followups() -> None:
    """Sequence steps: write due follow-up drafts for Review (never sent without approval)."""
    from app.modules.campaigns.sequences import draft_due_followups

    db = SessionLocal()
    try:
        draft_due_followups(db)
    except Exception:
        log.exception("follow-up drafting failed")
    finally:
        db.close()


def start_scheduler():
    from apscheduler.schedulers.background import BackgroundScheduler

    sched = BackgroundScheduler()
    sched.add_job(send_all_queues, "interval", minutes=1, id="send-queue", max_instances=1, coalesce=True)
    sched.add_job(read_all_inboxes, "interval", minutes=5, id="read-inboxes", max_instances=1, coalesce=True)
    sched.add_job(draft_followups, "interval", minutes=15, id="draft-followups", max_instances=1, coalesce=True)
    sched.start()
    return sched
