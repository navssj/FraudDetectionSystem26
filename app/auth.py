"""API-key auth with two roles: customer (submit/read) and analyst
(investigate, queue, review, audit). Enforced via X-API-Key header."""
from fastapi import Header, HTTPException

from .config import settings


def _role(key: str | None) -> str | None:
    if key == settings.ANALYST_API_KEY:
        return "analyst"
    if key == settings.CUSTOMER_API_KEY:
        return "customer"
    return None


def require_user(x_api_key: str | None = Header(default=None)) -> str:
    """Any authenticated caller."""
    role = _role(x_api_key)
    if role is None:
        raise HTTPException(status_code=401, detail="invalid or missing API key")
    return role


def require_analyst(x_api_key: str | None = Header(default=None)) -> str:
    """Analyst-only endpoints (investigate, queue, review, audit)."""
    role = _role(x_api_key)
    if role is None:
        raise HTTPException(status_code=401, detail="invalid or missing API key")
    if role != "analyst":
        raise HTTPException(status_code=403, detail="analyst role required")
    return role
