from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "合同审阅与审批 Agent"
    app_version: str = "2.0.0"
    database_url: str = "sqlite:///./data/contract_review_v2.db"
    data_dir: Path = Path("./data")
    seed_demo: bool = True
    max_upload_mb: int = 20
    max_document_pages: int = 300
    max_ocr_pages: int = 100
    max_docx_uncompressed_mb: int = 100
    max_docx_members: int = 2000
    task_timeout_seconds: float = 300.0
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    session_hours: int = 12
    session_cookie_secure: bool = False
    task_mode: str = "thread"
    redis_url: str = "redis://127.0.0.1:6379/0"
    task_queue_name: str = "contract-review"
    task_delay_seconds: float = 0.0
    ocr_enabled: bool = True
    ocr_min_chars_per_page: int = 20
    report_dir: Path | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("max_upload_mb")
    @classmethod
    def validate_upload_limit(cls, value: int) -> int:
        if value < 1 or value > 100:
            raise ValueError("MAX_UPLOAD_MB must be between 1 and 100")
        return value

    @field_validator("max_document_pages", "max_ocr_pages")
    @classmethod
    def validate_page_limits(cls, value: int) -> int:
        if value < 1 or value > 2000:
            raise ValueError("page limits must be between 1 and 2000")
        return value

    @field_validator("max_docx_uncompressed_mb", "max_docx_members")
    @classmethod
    def validate_docx_limits(cls, value: int) -> int:
        if value < 1 or value > 10000:
            raise ValueError("DOCX limits must be between 1 and 10000")
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @field_validator("task_mode")
    @classmethod
    def validate_task_mode(cls, value: str) -> str:
        if value not in {"inline", "thread", "redis"}:
            raise ValueError("TASK_MODE must be inline, thread, or redis")
        return value

    @field_validator("task_delay_seconds")
    @classmethod
    def validate_task_delay(cls, value: float) -> float:
        if value < 0 or value > 60:
            raise ValueError("TASK_DELAY_SECONDS must be between 0 and 60")
        return value

    @field_validator("task_timeout_seconds")
    @classmethod
    def validate_task_timeout(cls, value: float) -> float:
        if value < 0.01 or value > 3600:
            raise ValueError("TASK_TIMEOUT_SECONDS must be between 0.01 and 3600")
        return value

    @property
    def export_dir(self) -> Path:
        return self.report_dir or (self.data_dir / "exports")


@lru_cache
def get_settings() -> Settings:
    return Settings()

