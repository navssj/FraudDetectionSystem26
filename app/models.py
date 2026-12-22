"""Pydantic schemas — the constrained JSON contracts between layers."""
from typing import Literal, Optional
from pydantic import BaseModel, Field


# ── Intake ──────────────────────────────────────────────────────────
class ComplaintIn(BaseModel):
    """Customer complaint submitted through the portal."""
    customer_id: str = Field(min_length=1)
    transaction_id: str = Field(min_length=1)
    complaint_text: str = Field(min_length=5, max_length=4000)
    customer_location: Optional[str] = None          # self-reported location
    allegation_hint: Optional[str] = None            # optional UI dropdown value


class ComplaintExtraction(BaseModel):
    """GenAI intake output: constrained, machine-checkable facts."""
    allegation_type: Literal["unauthorized", "duplicate", "suspicious"]
    summary: str
    facts: dict = Field(default_factory=dict)        # amount, locations, device mentions…
    unknowns: list[str] = Field(default_factory=list)
    validation_flags: list[str] = Field(default_factory=list)  # injection / PII / off-policy
    llm_used: bool = False


# ── Evidence ────────────────────────────────────────────────────────
class EvidenceUnavailable(Exception):
    """Raised by read-only tools when a backing service is down/absent."""


class PolicyCitation(BaseModel):
    doc_id: str
    version: str
    section: str
    chunk_id: str
    passage: str
    score: float


# ── Recommendation & review ─────────────────────────────────────────
class Recommendation(BaseModel):
    """Normalized runtime output — never a final fraud verdict."""
    priority: Literal["high", "medium", "low"]
    recommended_route: str                            # e.g. escalate_full_review
    reasons: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    policy_abstained: bool = False
    human_review_required: bool = True                # invariant — always true


class ReviewIn(BaseModel):
    """Analyst disposition — the only path to a consequential decision."""
    analyst_id: str = Field(min_length=1)
    decision: Literal["approve", "reject"]
    rationale: str = Field(min_length=5)
    final_route: Optional[str] = None                 # override recommended route


class AuditEvent(BaseModel):
    seq: int
    case_id: str
    actor: str
    action: str
    detail: dict = Field(default_factory=dict)
    created_at: str
