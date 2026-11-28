from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "合同审阅与审批 Agent"
    app_version: str = "3.1.0"
    environment: str = "development"
    app_secret: str = "change-this-local-v3-secret"
    frontend_url: str = "http://127.0.0.1:3344/"
    database_url: str = "sqlite:///./data/contract_review_v2.db"
    data_dir: Path = Path("./data")
    auto_create_schema: bool = True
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
    login_rate_limit_attempts: int = 5
    login_rate_limit_window_seconds: int = 300
    password_reset_expose_token: bool = True
    password_reset_enabled: bool = True
    password_reset_minutes: int = 30
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True
    smtp_use_ssl: bool = False
    smtp_timeout_seconds: float = 10.0
    oidc_enabled: bool = False
    oidc_issuer: str = ""
    oidc_client_id: str = ""
    oidc_client_secret: str = ""
    oidc_redirect_url: str = "http://127.0.0.1:3344/api/auth/sso/oidc/callback"
    oidc_scopes: str = "openid email profile"
    oidc_default_role: str = "submitter"
    oidc_role_claim: str = "roles"
    oidc_role_mapping: str = '{"admin":"admin","legal_lead":"legal_lead","legal":"legal","finance":"finance","submitter":"submitter"}'
    oidc_http_timeout_seconds: float = 10.0
    saml_enabled: bool = False
    saml_sp_entity_id: str = "contract-review-agent"
    saml_acs_url: str = "http://127.0.0.1:3344/api/auth/sso/saml/acs"
    saml_idp_entity_id: str = ""
    saml_idp_sso_url: str = ""
    saml_idp_x509_cert: str = ""
    saml_sp_private_key: str = ""
    saml_sp_x509_cert: str = ""
    saml_default_role: str = "submitter"
    saml_email_attribute: str = "email"
    saml_name_attribute: str = "name"
    saml_role_attribute: str = "roles"
    saml_role_mapping: str = '{"admin":"admin","legal_lead":"legal_lead","legal":"legal","finance":"finance","submitter":"submitter"}'
    task_mode: str = "thread"
    redis_url: str = "redis://127.0.0.1:6379/0"
    task_queue_name: str = "contract-review"
    task_delay_seconds: float = 0.0
    task_requeue_enabled: bool = True
    task_requeue_after_seconds: int = 900
    task_requeue_interval_seconds: int = 60
    approval_escalation_enabled: bool = True
    approval_escalation_hours: float = 48.0
    approval_scheduler_enabled: bool = True
    scheduler_interval_seconds: int = 60
    ocr_enabled: bool = True
    ocr_min_chars_per_page: int = 20
    ocr_timeout_seconds: float = 180.0
    ocr_worker_concurrency: int = 1
    metrics_enabled: bool = True
    metrics_token: str = ""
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

    @field_validator("task_requeue_after_seconds", "task_requeue_interval_seconds")
    @classmethod
    def validate_task_requeue_values(cls, value: int) -> int:
        if value < 10 or value > 86400:
            raise ValueError("task requeue values must be between 10 and 86400")
        return value

    @field_validator("task_timeout_seconds")
    @classmethod
    def validate_task_timeout(cls, value: float) -> float:
        if value < 0.01 or value > 3600:
            raise ValueError("TASK_TIMEOUT_SECONDS must be between 0.01 and 3600")
        return value

    @field_validator("smtp_port")
    @classmethod
    def validate_smtp_port(cls, value: int) -> int:
        if value < 1 or value > 65535:
            raise ValueError("SMTP_PORT must be between 1 and 65535")
        return value

    @field_validator("smtp_timeout_seconds")
    @classmethod
    def validate_smtp_timeout(cls, value: float) -> float:
        if value < 0.1 or value > 60:
            raise ValueError("SMTP_TIMEOUT_SECONDS must be between 0.1 and 60")
        return value

    @field_validator("ocr_timeout_seconds")
    @classmethod
    def validate_ocr_timeout(cls, value: float) -> float:
        if value < 0.01 or value > 3600:
            raise ValueError("OCR_TIMEOUT_SECONDS must be between 0.01 and 3600")
        return value

    @field_validator("ocr_worker_concurrency")
    @classmethod
    def validate_ocr_concurrency(cls, value: int) -> int:
        if value < 1 or value > 16:
            raise ValueError("OCR_WORKER_CONCURRENCY must be between 1 and 16")
        return value

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"development", "test", "production"}:
            raise ValueError("ENVIRONMENT must be development, test, or production")
        return normalized

    @property
    def secure_cookies(self) -> bool:
        return self.session_cookie_secure or self.environment == "production"

    @model_validator(mode="after")
    def validate_production_boundaries(self):
        if self.environment == "production":
            if self.password_reset_expose_token:
                raise ValueError(
                    "生产环境必须设置 PASSWORD_RESET_EXPOSE_TOKEN=false"
                )
            if self.auto_create_schema:
                raise ValueError(
                    "生产环境必须关闭 AUTO_CREATE_SCHEMA，由 Alembic 管理数据库结构"
                )
            if (
                self.password_reset_enabled
                and not self.password_reset_expose_token
                and (not self.smtp_host or not self.smtp_from)
            ):
                raise ValueError(
                    "生产环境启用密码重置时必须配置 SMTP_HOST 和 SMTP_FROM"
                )
        return self

    @field_validator("login_rate_limit_attempts", "login_rate_limit_window_seconds")
    @classmethod
    def validate_login_limit(cls, value: int) -> int:
        if value < 1 or value > 86400:
            raise ValueError("login rate limit values must be between 1 and 86400")
        return value

    @field_validator("scheduler_interval_seconds")
    @classmethod
    def validate_scheduler_interval(cls, value: int) -> int:
        if value < 10 or value > 3600:
            raise ValueError("SCHEDULER_INTERVAL_SECONDS must be between 10 and 3600")
        return value

    @property
    def export_dir(self) -> Path:
        return self.report_dir or (self.data_dir / "exports")


@lru_cache
def get_settings() -> Settings:
    return Settings()

