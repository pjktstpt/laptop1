"""
Application configuration using Pydantic Settings.
Reads from environment variables and .env file.
"""
from __future__ import annotations

import os
from functools import lru_cache
from typing import List, Optional

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App ──────────────────────────────────────────────────────────────────
    app_env: str = Field(default="development", description="Environment: development | staging | production")
    app_name: str = Field(default="IRCTC Tourism Chatbot")
    app_version: str = Field(default="1.0.0")
    secret_key: str = Field(default="dev-secret-key-not-for-production-use")
    mock_mode: bool = Field(default=True, description="Use mock data instead of live services")
    debug: bool = Field(default=False)

    # ── Database ─────────────────────────────────────────────────────────────
    database_url: str = Field(
        default="postgresql+psycopg://irctc_user:irctc_password@localhost:5432/irctc_bot"
    )
    db_pool_size: int = Field(default=10)
    db_max_overflow: int = Field(default=20)
    db_pool_timeout: int = Field(default=30)
    db_echo: bool = Field(default=False)

    # ── Redis ─────────────────────────────────────────────────────────────────
    redis_url: str = Field(default="redis://localhost:6379/0")

    # ── OpenAI ───────────────────────────────────────────────────────────────
    openai_api_key: Optional[str] = Field(default=None)
    openai_model: str = Field(default="gpt-4o")
    openai_embedding_model: str = Field(default="text-embedding-3-small")
    openai_max_tokens: int = Field(default=4096)
    openai_temperature: float = Field(default=0.2)

    # ── WhatsApp ──────────────────────────────────────────────────────────────
    whatsapp_access_token: Optional[str] = Field(default=None)
    whatsapp_phone_number_id: Optional[str] = Field(default=None)
    whatsapp_business_account_id: Optional[str] = Field(default=None)
    whatsapp_verify_token: str = Field(default="irctc-verify-token-change-me")
    whatsapp_app_secret: Optional[str] = Field(default=None)
    whatsapp_enabled: bool = Field(default=False)
    whatsapp_api_version: str = Field(default="v21.0")

    # ── IRCTC Crawler ─────────────────────────────────────────────────────────
    irctc_base_url: str = Field(default="https://www.irctctourism.com/")
    irctc_search_url: str = Field(
        default="https://www.irctctourism.com/tourpacakage_search?searchKey=MUMBAI&tagType=ORIGIN&travelType=Domestic&sector=All"
    )
    crawler_enabled: bool = Field(default=False)
    crawler_delay_seconds: float = Field(default=2.0)
    crawler_max_retries: int = Field(default=3)
    crawler_timeout_seconds: int = Field(default=30)

    # ── Storage paths ─────────────────────────────────────────────────────────
    pdf_storage_path: str = Field(default="../storage/original_pdfs")
    extracted_data_path: str = Field(default="../storage/extracted_data")
    processed_data_path: str = Field(default="../storage/processed_documents")
    quarantine_path: str = Field(default="../storage/quarantined_documents")

    # ── Logging ───────────────────────────────────────────────────────────────
    log_level: str = Field(default="INFO")
    log_format: str = Field(default="json")  # "json" | "pretty"

    # ── Celery ────────────────────────────────────────────────────────────────
    celery_broker_url: str = Field(default="redis://localhost:6379/0")
    celery_result_backend: str = Field(default="redis://localhost:6379/1")
    celery_task_serializer: str = Field(default="json")
    celery_result_serializer: str = Field(default="json")

    # ── Admin ─────────────────────────────────────────────────────────────────
    admin_username: str = Field(default="admin")
    admin_password: str = Field(default="change-me-in-production")

    # ── CORS ──────────────────────────────────────────────────────────────────
    cors_origins: str = Field(default="http://localhost:5173,http://localhost:3000")

    # ── JWT ───────────────────────────────────────────────────────────────────
    jwt_algorithm: str = Field(default="HS256")
    jwt_access_token_expire_minutes: int = Field(default=60)

    # ── Rate limiting ─────────────────────────────────────────────────────────
    rate_limit_per_phone_per_minute: int = Field(default=20)
    rate_limit_per_ip_per_minute: int = Field(default=100)

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        valid = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper = v.upper()
        if upper not in valid:
            raise ValueError(f"log_level must be one of {valid}")
        return upper

    @field_validator("app_env")
    @classmethod
    def validate_app_env(cls, v: str) -> str:
        valid = {"development", "staging", "production"}
        lower = v.lower()
        if lower not in valid:
            raise ValueError(f"app_env must be one of {valid}")
        return lower

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        if self.app_env == "production":
            if self.secret_key in (
                "dev-secret-key-not-for-production-use",
                "change-this-to-a-random-secret-key-in-production",
            ):
                raise ValueError("SECRET_KEY must be changed in production!")
            if self.admin_password in ("change-me-in-production", "dev-admin-password-123"):
                raise ValueError("ADMIN_PASSWORD must be changed in production!")
        return self

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"

    @property
    def async_database_url(self) -> str:
        """Ensure we use psycopg async driver."""
        url = self.database_url
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()


# Convenience export
settings = get_settings()
