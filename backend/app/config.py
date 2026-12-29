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
    ai_provider: Literal["local", "ollama", "openai"] = "local"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    openai_api_key: str = ""
    openai_model: str = "gpt-4.1-mini"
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

    @model_validator(mode="after")
    def security(self):
        from cryptography.fernet import Fernet

        Fernet(self.token_key)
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


settings = Settings()
LIMIT = 5 * 1024 * 1024
