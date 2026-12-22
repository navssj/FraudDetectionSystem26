"""Application configuration loaded from environment / .env file."""
import os
from pathlib import Path

# Minimal .env loader (avoids hard dependency ordering issues in tests)
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
if _ENV_PATH.exists():
    for line in _ENV_PATH.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


class Settings:
    """Central settings; every value can be overridden via env vars."""

    LLM_API_KEY: str = os.environ.get("LLM_API_KEY") or os.environ.get("GOOGLE_API_KEY", "")
    LLM_PROVIDER: str = os.environ.get("LLM_PROVIDER", "gemini")
    LLM_MODEL: str = os.environ.get("LLM_MODEL", "gemini-2.0-flash")
    LLM_EMBED_MODEL: str = os.environ.get("LLM_EMBED_MODEL", "gemini-embedding-001")

    # Role-based API keys for the demo auth layer
    CUSTOMER_API_KEY: str = os.environ.get("CUSTOMER_API_KEY", "customer-demo-key")
    ANALYST_API_KEY: str = os.environ.get("ANALYST_API_KEY", "analyst-demo-key")

    DB_PATH: str = os.environ.get("DB_PATH", "fintrust.db")

    @property
    def llm_enabled(self) -> bool:
        return bool(self.LLM_API_KEY)

    @property
    def role_keys_distinct(self) -> bool:
        """RBAC collapses if customer and analyst share one credential."""
        return self.CUSTOMER_API_KEY != self.ANALYST_API_KEY


settings = Settings()
