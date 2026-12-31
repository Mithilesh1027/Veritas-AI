from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Claim, MonitoringWatch
from app.schemas.monitoring import WatchCreate, WatchList

router = APIRouter(prefix="/api/monitoring", tags=["monitoring"])


def _watch_dict(watch: MonitoringWatch, claim: Claim) -> dict:
    return {"claim_id": claim.id, "claim_text": claim.text, "enabled": watch.enabled,
            "interval_minutes": watch.interval_minutes, "next_check_at": watch.next_check_at,
            "last_checked_at": watch.last_checked_at, "last_run_id": watch.last_run_id,
            "last_error": watch.last_error}


@router.get("/watchlist", response_model=WatchList)
def list_watchlist(db: Session = Depends(get_db)) -> WatchList:
    rows = db.execute(select(MonitoringWatch, Claim).join(Claim, Claim.id == MonitoringWatch.claim_id)
                      .order_by(MonitoringWatch.created_at.asc())).all()
    return WatchList(items=[_watch_dict(watch, claim) for watch, claim in rows])


@router.post("/watchlist", response_model=WatchList, status_code=201)
def add_watch(payload: WatchCreate, db: Session = Depends(get_db)) -> WatchList:
    claim = db.get(Claim, payload.claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")
    now = datetime.now(timezone.utc)
    watch = db.get(MonitoringWatch, claim.id)
    if watch:
        watch.enabled = True
        watch.interval_minutes = payload.interval_minutes
        watch.next_check_at = now
        watch.last_error = None
    else:
        watch = MonitoringWatch(claim_id=claim.id, interval_minutes=payload.interval_minutes,
                                enabled=True, next_check_at=now)
        db.add(watch)
    db.commit()
    rows = db.execute(select(MonitoringWatch, Claim).join(Claim, Claim.id == MonitoringWatch.claim_id)
                      .order_by(MonitoringWatch.created_at.asc())).all()
    return WatchList(items=[_watch_dict(item, saved_claim) for item, saved_claim in rows])


@router.delete("/watchlist/{claim_id}", status_code=204)
def remove_watch(claim_id: str, db: Session = Depends(get_db)) -> None:
    watch = db.get(MonitoringWatch, claim_id)
    if not watch:
        raise HTTPException(status_code=404, detail="Claim is not on the monitoring watchlist.")
    db.delete(watch)
    db.commit()
