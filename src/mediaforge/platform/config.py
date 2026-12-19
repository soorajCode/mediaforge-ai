"""Runtime configuration. Non-secret settings only; secrets come from :mod:`mediaforge.platform.secrets`."""

from __future__ import annotations

from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Mode = Literal["mock", "live"]


class Settings(BaseSettings):
    """Settings read from environment variables prefixed with ``MEDIAFORGE_`` (or a ``.env`` file)."""

    model_config = SettingsConfigDict(env_prefix="MEDIAFORGE_", env_file=".env", extra="ignore")

    mode: Mode = "mock"
    data_dir: Path = Path("./var")
    database_url: str | None = None
    host: str = "127.0.0.1"
    port: int = 8000
    timezone: str = "Asia/Kolkata"
    reporting_currency: str = "INR"
    # FX used to convert provider estimates (usually USD) into the reporting currency.
    fx_usd_inr: Decimal = Decimal("92.1")
    # Tax + card FX overhead applied to foreign-currency provider prices (assumption A2 in cost model).
    foreign_cost_overhead: Decimal = Decimal("1.20")

    # Job runner
    worker_poll_interval_s: float = 1.0
    worker_lease_s: float = 60.0
    worker_id: str | None = None
    retry_base_s: float = 2.0
    retry_max_s: float = 300.0

    # Providers (selected by configuration; no vendor is assumed)
    llm_provider: str = "mock"
    llm_model: str | None = None
    llm_base_url: str | None = None
    embedding_provider: str = "lexical"
    embedding_model: str | None = None
    mock_ledger_path: Path | None = None
    mock_llm_delay_s: float = 0.0

    # Discovery
    semantic_duplicate_threshold: float | None = None
    near_exact_threshold: float = 92.0
    youtube_api_key_ref: str = "youtube_data_api_key"

    # Test seam. Never set in normal operation.
    fault_injection: str | None = Field(default=None, description="e.g. 'crash_after_submit:propose_angles.generate'")

    cors_origins: list[str] = ["http://127.0.0.1:5173", "http://localhost:5173"]

    @field_validator("host")
    @classmethod
    def _loopback_only(cls, v: str) -> str:
        if v not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("The pilot API must bind to a loopback address only (ADR-0013).")
        return v

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{(self.data_dir / 'mediaforge.db').resolve()}"

    @property
    def assets_dir(self) -> Path:
        return self.data_dir / "assets"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
