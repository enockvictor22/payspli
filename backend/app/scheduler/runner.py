"""Optional in-process APScheduler runner (single instance, MVP).

Disabled by default (ENABLE_SCHEDULER=false): the free external cron calls
POST /internal/scheduler/tick instead. When enabled, runs one tick per day.
"""

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.integrations.payments.factory import get_payment_provider
from app.services import scheduler_service

logger = logging.getLogger(__name__)
_scheduler: BackgroundScheduler | None = None


def _tick() -> None:
    with Session(SessionLocal.kw["bind"]) as db:  # type: ignore[arg-type]
        summary = scheduler_service.run_tick(db, provider=get_payment_provider())
    logger.info("scheduler_tick summary=%s", summary)


def start_scheduler() -> BackgroundScheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = BackgroundScheduler(timezone="UTC")
        _scheduler.add_job(_tick, "interval", days=1, id="paycycle-tick")
        _scheduler.start()
    return _scheduler


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
