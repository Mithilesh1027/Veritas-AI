from fastapi import APIRouter

from app.core.config import get_settings
from app.db.session import check_database
from app.schemas.system import SystemStatus
from app.services.providers import get_providers
from app.services.ml.classifier import status as ml_classifier_status

router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("/status", response_model=SystemStatus)
def system_status() -> SystemStatus:
    s = get_settings()
    db_ok, db_err = check_database()
    mode = s.data_mode
    b = get_providers()
    return SystemStatus(
        app=s.app_name,
        version=s.app_version,
        data_mode=mode,
        database="AVAILABLE" if db_ok else "UNAVAILABLE",
        database_error=db_err,
        search_provider="CONFIGURED" if s.search_api_key else "NOT_CONFIGURED",
        factcheck_provider="CONFIGURED" if s.factcheck_api_key or (mode == "LIVE" and s.search_api_key) else "NOT_CONFIGURED",
        llm_provider="CONFIGURED" if (s.llm_provider == "local" and s.llm_model) else "NOT_CONFIGURED",
        ml_classifier=ml_classifier_status(),
        search_backend=b.search.name,
        factcheck_backend=b.factcheck.name,
        notice="DEMO DATA - NOT LIVE EVIDENCE" if mode == "DEMO" else "Live retrieval enabled",
    )
