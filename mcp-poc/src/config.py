"""Application configuration.

Usage:
    from src.config import settings

    print(settings.rundeck_url)
    settings.configure_logging()  # optional helper to set up logging

Notes:
- Requires: pydantic>=2.0 and python-dotenv
- Put a local `.env` at the project root (mcp-poc/.env). See .env.example next to this file.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from pydantic import BaseSettings, Field, SecretStr, AnyUrl, ValidationError

# Attempt to load .env from project root (mcp-poc/.env)
ROOT = Path(__file__).resolve().parents[1]  # src/ -> project root
_dotenv_path = ROOT / ".env"
load_dotenv(dotenv_path=_dotenv_path, override=False)

# AI / LLM
anthropic_api_key: Optional[SecretStr] = Field(None, env="ANTHROPIC_API_KEY")

# Controls
max_retries: int = Field(3, env="MAX_RETRIES")
integration_test: bool = Field(False, env="INTEGRATION_TEST")


class Settings(BaseSettings):
    # General
    env: str = Field("development", env="MCP_POC_ENV")
    port: int = Field(8000, env="PORT")
    log_level: str = Field("INFO", env="LOG_LEVEL")

    # ServiceNow
    servicenow_url: Optional[AnyUrl] = Field(None, env="SERVICENOW_URL")
    servicenow_user: Optional[str] = Field(None, env="SERVICENOW_USER")
    servicenow_password: Optional[SecretStr] = Field(None, env="SERVICENOW_PASSWORD")
    servicenow_token: Optional[SecretStr] = Field(None, env="SERVICENOW_API_TOKEN")

    # Rundeck
    rundeck_url: Optional[AnyUrl] = Field(None, env="RUNDECK_URL")
    rundeck_token: Optional[SecretStr] = Field(None, env="RUNDECK_TOKEN")

    # Internal MCP / other APIs
    mcp_api_url: AnyUrl = Field("http://localhost:3000", env="MCP_API_URL")
    mcp_api_key: Optional[SecretStr] = Field(None, env="MCP_API_KEY")

    # Timeouts & flags
    request_timeout_seconds: int = Field(30, env="REQUEST_TIMEOUT")
    debug: bool = Field(False, env="DEBUG")

    class Config:
        # pydantic v1 used `env_file`; for safety we're already using python-dotenv above.
        # This keeps the Settings simple and predictable.
        validate_assignment = True

    def configure_logging(self) -> None:
        """Configure root logging using the configured LOG_LEVEL.

        Call this early from `main.py` so all modules inherit the configuration.
        """
        level = getattr(logging, self.log_level.upper(), logging.INFO)
        logging.basicConfig(
            level=level,
            format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        )
        # Optionally tweak requests/urllib3 verbosity
        if self.debug:
            logging.getLogger("urllib3").setLevel(logging.DEBUG)

    def require_external_credentials(self) -> None:
        """Simple validation helper to ensure required credentials are present.

        Raises ValidationError if a required credential is missing.
        Use this in startup checks.
        """
        missing = []
        # Example rules: if ServiceNow is configured, require some credential.
        if self.servicenow_url and not (self.servicenow_password or self.servicenow_token):
            missing.append("SERVICE NOW credential (SERVICENOW_PASSWORD or SERVICENOW_API_TOKEN)")
        if self.rundeck_url and not self.rundeck_token:
            missing.append("RUNDECK_TOKEN")

        if missing:
            raise ValidationError(
                [
                    {
                        "loc": ("startup",),
                        "msg": "Missing credentials: " + ", ".join(missing),
                        "type": "value_error.missing",
                    }
                ],
                model=self.__class__,
            )


# Single shared settings instance to import across the codebase.
try:
    settings = Settings()
except ValidationError as e:  # pydantic validation (e.g., bad URL formats)
    # Fail fast with a helpful message. In production you may want to log and exit.
    raise

# Convenience: make configure_logging available at module level.
def configure_logging() -> None:
    settings.configure_logging()
