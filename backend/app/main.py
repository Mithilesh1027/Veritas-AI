import logging
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect

from app.api import analyze, evidence, intelligence, monitoring, system
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.session import engine
from app.services.monitoring_worker import monitoring_loop

setup_logging()
log = logging.getLogger("veritas")
settings = get_settings()

@asynccontextmanager
async def lifespan(_: FastAPI):
    log.info("VERITAS AI starting in %s mode", settings.data_mode)
    monitor_task = None
    try:
        try:
            watchlist_ready = inspect(engine).has_table("monitoring_watchlist")
        except Exception as exc:  # DB availability is reported separately; it must not block API startup.
            watchlist_ready = False
            log.warning("Background monitoring is idle because the database is unavailable (%s)", type(exc).__name__)
        if watchlist_ready:
            monitor_task = asyncio.create_task(monitoring_loop(), name="veritas-monitoring")
        else:
            log.warning("Background monitoring is idle; run `alembic upgrade head` to create its watchlist table")
        yield
    finally:
        if monitor_task:
            monitor_task.cancel()
            try:
                await monitor_task
            except asyncio.CancelledError:
                pass


app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)
app.include_router(system.router)
app.include_router(analyze.router)
app.include_router(evidence.router)
app.include_router(intelligence.router)
app.include_router(monitoring.router)
