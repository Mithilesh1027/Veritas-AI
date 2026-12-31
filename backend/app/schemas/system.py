from typing import Literal
from pydantic import BaseModel

ComponentState = Literal["CONFIGURED", "NOT_CONFIGURED", "AVAILABLE", "UNAVAILABLE"]


class SystemStatus(BaseModel):
    app: str
    version: str
    data_mode: Literal["DEMO", "LIVE"]
    database: ComponentState
    database_error: str | None = None
    search_provider: ComponentState
    factcheck_provider: ComponentState
    llm_provider: ComponentState
    ml_classifier: ComponentState
    search_backend: str
    factcheck_backend: str
    notice: str
