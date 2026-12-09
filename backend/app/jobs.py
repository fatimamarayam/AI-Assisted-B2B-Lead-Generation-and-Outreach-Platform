"""Background scheduler (APScheduler): sends queued emails every minute for every workspace."""
import logging

from sqlalchemy import distinct, select

from app.core.db import SessionLocal

log = logging.getLogger("leadora.jobs")


def send_all_queues() -> None:
    from app.modules.campaigns.models import Message
    from app.modules.campaigns.service import process_queue

    db = SessionLocal()
    try:
        for ws in db.scalars(select(distinct(Message.workspace_id)).where(Message.status == "Queued")):
            try:
                process_queue(db, ws)
            except Exception:
                log.exception("send queue failed for workspace %s", ws)
    finally:
        db.close()


def start_scheduler():
    from apscheduler.schedulers.background import BackgroundScheduler

    sched = BackgroundScheduler()
    sched.add_job(send_all_queues, "interval", minutes=1, id="send-queue", max_instances=1, coalesce=True)
    sched.start()
    return sched
