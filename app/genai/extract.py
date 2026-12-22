"""Complaint intake: extract constrained JSON facts + validation flags.

LLM path is used when a key is configured; a deterministic heuristic
extractor produces the identical schema otherwise (and in tests).
"""
import re

from ..models import ComplaintExtraction
from . import llm

# Instruction-like patterns that suggest prompt-injection attempts
_INJECTION_PATTERNS = [
    r"ignore (all |any |previous )?instructions",
    r"system prompt", r"you are now", r"developer mode",
    r"approve (the|this|my) (dispute|claim|refund)", r"\boverride\b",
]

_KEYWORDS = {
    "unauthorized": [r"unauthori[sz]ed", r"did not (make|authorize|do)",
                     r"never (made|authorized)", r"not (mine|my transaction)",
                     r"fraud"],
    "duplicate":    [r"duplicate", r"charged (twice|two times|double)",
                     r"same (amount|charge) (twice|again)"],
}


def _detect_flags(text: str) -> list[str]:
    flags = []
    low = text.lower()
    if any(re.search(p, low) for p in _INJECTION_PATTERNS):
        flags.append("possible_prompt_injection")
    if re.search(r"\b\d{12,19}\b", text):
        flags.append("possible_card_number_in_text")
    if len(text) < 20:
        flags.append("insufficient_detail")
    return flags


def _heuristic_extract(text: str, hint: str | None) -> ComplaintExtraction:
    """Deterministic extractor — same schema as the LLM path."""
    low = text.lower()
    allegation = "suspicious"
    if hint in ("unauthorized", "duplicate", "suspicious"):
        allegation = hint
    else:
        for label, patterns in _KEYWORDS.items():
            if any(re.search(p, low) for p in patterns):
                allegation = label
                break

    facts: dict = {}
    if m := re.search(r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d+)?)", low):
        facts["reported_amount_inr"] = float(m.group(1).replace(",", ""))
    for city in ("bengaluru", "mumbai", "chennai", "pune", "delhi"):
        if city in low:
            facts.setdefault("locations_mentioned", []).append(city.title())
    if re.search(r"device|phone|laptop", low):
        facts["device_mentioned"] = True

    unknowns = [u for u, present in
                (("authentication_evidence", "otp" in low or "verified" in low),
                 ("transaction_time", bool(re.search(r"\d{1,2}[.:]\d{2}", low))))
                if not present]

    summary = text.strip().replace("\n", " ")[:140]
    return ComplaintExtraction(
        allegation_type=allegation, summary=summary, facts=facts,
        unknowns=unknowns, validation_flags=_detect_flags(text), llm_used=False,
    )


def extract_complaint(text: str, hint: str | None = None) -> ComplaintExtraction:
    """LLM-first extraction, always validated against the schema, with
    heuristic fallback. Flags are computed locally in every case so an
    injection attempt can never be silently approved by the model."""
    raw = llm.generate_json(
        "Extract fraud-dispute facts from this customer complaint as JSON with "
        "keys allegation_type(unauthorized|duplicate|suspicious), summary, "
        "facts(object), unknowns(array). Complaint: " + text
    )
    if raw:
        try:
            ext = ComplaintExtraction(**{**raw, "llm_used": True})
            # local flag detection always runs — never trust the model alone
            ext.validation_flags = sorted(set(ext.validation_flags) | set(_detect_flags(text)))
            return ext
        except Exception:
            pass                                        # fall through to heuristic
    return _heuristic_extract(text, hint)
