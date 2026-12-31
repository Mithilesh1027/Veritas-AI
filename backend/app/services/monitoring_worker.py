"""Opt-in scheduler for persistent monitoring watchlist entries."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import MonitoringWatch

log = logging.getLogger("veritas.monitoring")


def run_due_checks(now: datetime | None = None, batch_size: int = 10) -> int:
    """Run due watches serially and return the number of completed attempts."""
    now = now or datetime.now(timezone.utc)
    from app.api.evidence import retrieve_evidence
    from app.services.providers import get_providers

    processed = 0
    with SessionLocal() as db:
        due = db.scalars(select(MonitoringWatch).where(
            MonitoringWatch.enabled.is_(True), MonitoringWatch.next_check_at <= now,
        ).order_by(MonitoringWatch.next_check_at.asc()).limit(batch_size)).all()
        for watch in due:
            claim_id = watch.claim_id
            watch.next_check_at = now + timedelta(minutes=watch.interval_minutes)
            db.commit()  # Reserve this slot before doing network I/O.
            try:
                result = retrieve_evidence(claim_id, db=db, providers=get_providers())
                saved = db.get(MonitoringWatch, claim_id)
                if saved:
                    saved.last_checked_at = datetime.now(timezone.utc)
                    saved.last_run_id = result.retrieval_id
                    saved.last_error = ("; ".join(result.notices[:2]) if result.status == "FAILED" else None)
                    db.commit()
                processed += 1
            except Exception as exc:  # noqa: BLE001 - isolate one watch so later entries still run
                log.exception("Background retrieval failed for claim %s", claim_id)
                db.rollback()
                saved = db.get(MonitoringWatch, claim_id)
                if saved:
                    saved.last_checked_at = datetime.now(timezone.utc)
                    saved.last_error = f"Monitoring check failed ({type(exc).__name__})."
                    saved.next_check_at = datetime.now(timezone.utc) + timedelta(minutes=saved.interval_minutes)
                    db.commit()
                processed += 1
    return processed


async def monitoring_loop() -> None:
    poll_seconds = max(5, min(get_settings().monitoring_poll_seconds, 3600))
    while True:
        try:
            await asyncio.to_thread(run_due_checks)
        except Exception:  # noqa: BLE001 - keep the long-lived task alive after transient DB errors
            log.exception("Monitoring scheduler cycle failed")
        await asyncio.sleep(poll_seconds)
