"""LLM client — Google Gemini when LLM_API_KEY is set, deterministic
offline fallback otherwise so the whole system stays testable."""
import json

from ..config import settings

_client = None


def _gemini_client():
    global _client
    if _client is None:
        from google import genai                     # provided by google-genai
        _client = genai.Client(api_key=settings.LLM_API_KEY)
    return _client


def generate_json(prompt: str) -> dict | None:
    """Ask the LLM for a JSON object. Returns None when no key/failure —
    callers must always have a deterministic fallback path."""
    if not settings.llm_enabled:
        return None
    try:
        resp = _gemini_client().models.generate_content(
            model=settings.LLM_MODEL,
            contents=prompt + "\n\nRespond with a single JSON object only.",
            config={"response_mime_type": "application/json"},
        )
        return json.loads(resp.text)
    except Exception:
        return None                                     # graceful degradation


def embed(texts: list[str]) -> list[list[float]] | None:
    """Dense embeddings via the configured provider; None when no key/failure —
    callers must keep a deterministic retrieval fallback."""
    if not settings.llm_enabled:
        return None
    try:
        resp = _gemini_client().models.embed_content(
            model=settings.LLM_EMBED_MODEL, contents=texts)
        return [e.values for e in resp.embeddings]
    except Exception:
        return None                                     # graceful degradation


def llm_status() -> dict:
    return {"enabled": settings.llm_enabled,
            "provider": settings.LLM_PROVIDER,
            "model": settings.LLM_MODEL if settings.llm_enabled else None,
            "embed_model": settings.LLM_EMBED_MODEL if settings.llm_enabled else None}
