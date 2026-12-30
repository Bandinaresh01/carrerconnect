from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True
    )
    app_token: str = Field(min_length=32)
    mcp_token: str = Field(min_length=32)
    token_key: str = Field(min_length=44)
    demo: bool = False
    database_url: str = "sqlite:///storage/career.db"
    base_url: str = "http://localhost:3000"
    cors_allowed_origins: str = ""
    ai_provider: Literal["local", "ollama", "openai"] = "local"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    openai_api_key: str = ""
    openai_model: str = "gpt-4.1-mini"
    linkedin_client_id: str = ""
    linkedin_client_secret: str = Field(default="", repr=False)
    linkedin_redirect_uri: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    job_boards: str = ""
    imap_host: str = ""
    imap_user: str = ""
    imap_password: str = ""
    imap_folder: str = "JobAlerts"
    mcp_issuer: str = ""
    mcp_jwks_url: str = ""
    mcp_subject: str = ""

    tenant_dir: str = "storage/tenants"
    registration: bool = True
    production: bool = False
    local_outbox: str = "storage/outbox"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = ""
    adzuna_id: str = ""
    adzuna_key: str = ""
    storage_provider: Literal["drive", "s3"] = "drive"
    s3_bucket: str = ""
    s3_endpoint: str = ""
    s3_region: str = "auto"
    short_origin: str = ""
    redis_url: str = ""
    clamd_socket: str = ""

    @model_validator(mode="after")
    def security(self):
        from urllib.parse import urlsplit

        from cryptography.fernet import Fernet

        Fernet(self.token_key)
        if self.database_url.startswith("postgres://"):
            self.database_url = self.database_url.replace("postgres://", "postgresql+psycopg://", 1)
        elif self.database_url.startswith("postgresql://"):
            self.database_url = self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        for value in (self.short_origin, self.base_url):
            if value:
                parts = urlsplit(value)
                if (
                    not parts.hostname
                    or parts.username
                    or parts.password
                    or parts.path
                    or parts.query
                    or parts.fragment
                    or parts.scheme not in {"https", "http"}
                ):
                    raise ValueError(
                        "Use an origin without credentials, path or trailing slash"
                    )
        if (
            self.linkedin_redirect_uri
            and self.linkedin_redirect_uri != self.base_url + "/api/linkedin/callback"
        ):
            raise ValueError(
                "LINKEDIN_REDIRECT_URI must be BASE_URL followed by /api/linkedin/callback"
            )
        if self.short_origin and not self.short_origin.startswith("https://"):
            raise ValueError("Short links require HTTPS")
        if self.s3_endpoint and not self.s3_endpoint.startswith("https://"):
            raise ValueError("Use HTTPS for object storage")
        if self.production and (
            self.demo
            or not self.base_url.startswith("https://")
            or not self.database_url.startswith("postgresql+psycopg://")
            or not self.mail_from
            or not self.redis_url
            or not self.smtp_host
        ):
            raise ValueError(
                "Production requires HTTPS, PostgreSQL, Redis and SMTP with demo disabled"
            )
        if self.app_token == self.mcp_token:
            raise ValueError("Use independent application and MCP tokens")
        if self.mcp_issuer and not (
            self.mcp_subject
            and self.mcp_jwks_url.startswith("https://")
            and self.mcp_issuer.startswith("https://")
            and self.base_url.startswith("https://")
        ):
            raise ValueError("OAuth requires HTTPS, JWKS and a pinned subject")
        return self


def load_settings():
    import json
    import os

    secret = os.getenv("CC_SECRET_ID")
    if secret:
        import boto3

        payload = json.loads(
            boto3.client("secretsmanager").get_secret_value(SecretId=secret)[
                "SecretString"
            ]
        )
        supplied = {k.lower(): v for k, v in payload.items()}
    elif directory := os.getenv("CC_SECRETS_DIR"):
        from pathlib import Path

        supplied = {
            p.name.lower(): p.read_text().strip()
            for p in Path(directory).iterdir()
            if p.name.lower() in Settings.model_fields and p.is_file()
        }
    else:
        supplied = {}
    cfg = Settings(
        _env_file=None if secret or os.getenv("CC_SECRETS_DIR") else ".env", **supplied
    )
    if (
        os.getenv("PRODUCTION", "").lower() in ("true", "1", "yes")
        and not cfg.production
    ):
        raise ValueError("Conflicting production settings")
    if cfg.production:
        for key in (
            "app_token",
            "mcp_token",
            "token_key",
            "database_url",
            "redis_url",
            "smtp_password",
            "imap_password",
            "google_client_secret",
            "linkedin_client_secret",
            "openai_api_key",
            "adzuna_key",
        ):
            if getattr(cfg, key) and not supplied.get(key):
                raise ValueError(
                    "Production credentials require a managed secret source"
                )
    return cfg


settings = load_settings()
LIMIT = 5 * 1024 * 1024
