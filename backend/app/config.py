"""Application settings (pydantic-settings)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    pghost: str = Field("127.0.0.1", alias="PGHOST")
    pgport: int = Field(55432, alias="PGPORT")
    pgdatabase: str = Field("store_ops_poc_demo", alias="PGDATABASE")
    pguser: str = Field("store_app", alias="PGUSER")
    pgpassword: str = Field("", alias="PGPASSWORD")
    store_app_password: str = Field("store_app_demo_only", alias="STORE_APP_PASSWORD")

    demo_mode: bool = Field(True, alias="DEMO_MODE")
    demo_user_password: str = Field("g10x-demo-only", alias="DEMO_USER_PASSWORD")
    demo_confirm_db_prefix: str = Field("store_ops_poc_demo", alias="DEMO_CONFIRM_DB_PREFIX")

    session_idle_minutes: int = Field(30, alias="SESSION_IDLE_MINUTES")
    session_absolute_hours: int = Field(8, alias="SESSION_ABSOLUTE_HOURS")
    session_cookie_name: str = Field("g10x_session", alias="SESSION_COOKIE_NAME")
    csrf_cookie_name: str = Field("csrf_token", alias="CSRF_COOKIE_NAME")

    cors_origins: str = Field(
        "http://localhost:5173,http://127.0.0.1:5173",
        alias="CORS_ORIGINS",
    )

    lumix_mode: str = Field("mock", alias="LUMIX_MODE")
    lumi_registry_token: str = Field("", alias="LUMI_REGISTRY_TOKEN")
    # Bedrock (preferred): assume-role into the paying account; base creds from `aws configure` (no keys in .env).
    bedrock_region: str = Field("", alias="BEDROCK_REGION")
    bedrock_role_arn: str = Field("", alias="BEDROCK_ROLE_ARN")
    bedrock_role_arn_ssm_param: str = Field("", alias="BEDROCK_ROLE_ARN_SSM_PARAM")
    bedrock_model_id: str = Field(
        "us.anthropic.claude-haiku-4-5-20251001-v1:0",
        alias="BEDROCK_MODEL_ID",
    )
    bedrock_max_tokens: int = Field(1024, alias="BEDROCK_MAX_TOKENS")
    bedrock_classify_concurrency: int = Field(8, alias="BEDROCK_CLASSIFY_CONCURRENCY")
    # Legacy / override (optional — omit when using BEDROCK_ROLE_ARN + aws configure)
    aws_region: str = Field("", alias="AWS_REGION")
    aws_access_key_id: str = Field("", alias="AWS_ACCESS_KEY_ID")
    aws_secret_access_key: str = Field("", alias="AWS_SECRET_ACCESS_KEY")
    aws_session_token: str = Field("", alias="AWS_SESSION_TOKEN")
    lumix_ro_user: str = Field("lumix_reader", alias="LUMIX_RO_USER")
    lumix_ro_password: str = Field("", alias="LUMIX_RO_PASSWORD")
    lumix_timeout_seconds: int = Field(18, alias="LUMIX_TIMEOUT_SECONDS")
    lumix_bedrock_model: str = Field("", alias="LUMIX_BEDROCK_MODEL")
    lumix_bedrock_model_fast: str = Field("", alias="LUMIX_BEDROCK_MODEL_FAST")
    lumix_bedrock_fallback: str = Field("", alias="LUMIX_BEDROCK_FALLBACK")

    def effective_bedrock_region(self) -> str:
        return (self.bedrock_region or self.aws_region or "us-east-1").strip()

    def bedrock_litellm_model(self) -> str:
        if self.lumix_bedrock_model.strip():
            mid = self.lumix_bedrock_model.strip()
        else:
            mid = self.bedrock_model_id.strip() or "us.anthropic.claude-haiku-4-5-20251001-v1:0"
        return mid if mid.startswith("bedrock/") else f"bedrock/{mid}"

    def bedrock_litellm_fallback(self) -> str | None:
        raw = (self.lumix_bedrock_fallback or self.lumix_bedrock_model_fast or "").strip()
        if not raw:
            return None
        return raw if raw.startswith("bedrock/") else f"bedrock/{raw}"

    @property
    def cors_origin_list(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]

    def pg_dsn(
        self,
        user: str | None = None,
        password: str | None = None,
        *,
        connect_timeout: int = 10,
    ) -> str:
        u = user or self.pguser
        if password is not None:
            pw = password
        elif u == "store_app":
            pw = self.store_app_password
        elif u == self.lumix_ro_user:
            pw = self.lumix_ro_password or self.lumix_ro_password_default()
        elif u == "postgres":
            pw = self.pgpassword or "demo_local_only"
        else:
            pw = self.pgpassword
        return (
            f"host={self.pghost} port={self.pgport} dbname={self.pgdatabase} "
            f"user={u} password={pw} connect_timeout={connect_timeout} "
            f"options='-c timezone=UTC'"
        )

    @staticmethod
    def lumix_ro_password_default() -> str:
        return "lumix_ro_demo_only"

    def store_app_dsn(self) -> str:
        return self.pg_dsn(user="store_app", password=self.store_app_password)

    def lumix_ro_dsn(self) -> str:
        pw = self.lumix_ro_password or self.lumix_ro_password_default()
        return self.pg_dsn(user=self.lumix_ro_user, password=pw)

    def postgres_admin_dsn(self) -> str:
        return self.pg_dsn(user="postgres", password=self.pgpassword or "demo_local_only")


@lru_cache
def get_settings() -> Settings:
    return Settings()