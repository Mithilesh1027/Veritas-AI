"""Central configuration. All secrets come from environment variables only."""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "VERITAS AI"
    app_version: str = "0.1.0"
    demo_mode: bool = True
    database_url: str = "postgresql+psycopg://veritas:veritas@localhost:5432/veritas"
    cors_origins: str = "http://localhost:5173"

    # Provider keys (never sent to the frontend). Empty = not configured.
    search_api_key: str = ""
    factcheck_api_key: str = ""
    llm_provider: str = "none"  # local | none (external providers are intentionally not supported)
    llm_api_key: str = ""
    llm_model: str = ""
    llm_base_url: str = "http://127.0.0.1:1234/v1"
    llm_timeout_s: float = 25.0
    ml_model_path: str = ""
    nli_model_path: str = ""  # Optional local transformers NLI model directory
    semantic_model_path: str = ""  # Optional local sentence-transformers directory
    tesseract_cmd: str = ""  # Optional path to the Tesseract executable for image OCR

    # Retrieval
    search_timeout_s: float = 10.0
    search_results_per_query: int = 10
    max_queries_per_claim: int = 6
    search_min_interval_s: float = 1.1  # spacing between live requests, to respect provider rate limits
    search_language: str = "en"
    monitoring_poll_seconds: int = 30

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def data_mode(self) -> str:
        """LIVE only when demo is off AND a search provider is configured."""
        if self.demo_mode or not self.search_api_key:
            return "DEMO"
        return "LIVE"


@lru_cache
def get_settings() -> Settings:
    return Settings()
