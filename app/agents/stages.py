"""The five investigation stages shared by both runtimes (LangGraph & ADK).

Each stage is a pure function over the case state, writes no DB records
itself, and returns JSON-serializable output. Keeping the logic here means
LangGraph and ADK run *the same* specialist work — only orchestration differs.
"""
from .. import db
from ..genai.extract import extract_complaint
from ..genai.rag import policy_index
from ..models import EvidenceUnavailable, Recommendation
from ..tools import evidence


def _audit(case: dict, actor: str, action: str, detail: dict | None = None):
    """Every investigation step and evidence fetch lands in the append-only
    audit log (POL-RVW-01 §5.4), attributed to the agent/tool that ran it."""
    db.store.audit(case["case_id"], actor, action, detail or {})


# 1 ── Complaint intake / GenAI assistant ─────────────────────────────
def stage_intake(case: dict) -> dict:
    ext = extract_complaint(case["complaint_text"], case.get("allegation_hint"))
    _audit(case, "agent:intake", "intake_extracted",
           {"allegation_type": ext.allegation_type, "llm_used": ext.llm_used,
            "unknowns": ext.unknowns, "validation_flags": ext.validation_flags})
    return ext.model_dump()


# 2 ── Transaction & device evidence agent ────────────────────────────
def stage_evidence(case: dict) -> dict:
    out: dict = {"source_ids": [], "unavailable": []}
    for name, fn, arg in (
        ("transaction", evidence.get_transaction, case["transaction_id"]),
        ("device", evidence.get_device_signals, case["transaction_id"]),
        ("duplicates", evidence.find_duplicate_transactions, case["transaction_id"]),
    ):
        try:
            out[name] = fn(arg)
            ids = ([d["source_id"] for d in out[name]] if name == "duplicates"
                   else [out[name]["source_id"]])
            out["source_ids"] += ids
            _audit(case, f"tool:{name}", "evidence_fetched",
                   {"tool": name, "source_ids": ids})
        except EvidenceUnavailable as e:
            out[name] = None
            out["unavailable"].append(str(e))
            _audit(case, f"tool:{name}", "evidence_unavailable",
                   {"tool": name, "error": str(e)})
    return out


# 3 ── Risk indicator / customer history agent ────────────────────────
def stage_risk(case: dict, ev: dict) -> dict:
    indicators, contradictions, missing = [], [], list(ev["unavailable"])

    try:
        history = evidence.get_customer_history(case["customer_id"])
        ev["source_ids"].append(history["source_id"])
        _audit(case, "tool:history", "evidence_fetched",
               {"tool": "history", "source_ids": [history["source_id"]]})
    except EvidenceUnavailable as e:
        history, missing = None, missing + [str(e)]
        _audit(case, "tool:history", "evidence_unavailable",
               {"tool": "history", "error": str(e)})

    txn, dev = ev.get("transaction"), ev.get("device")
    if txn and case.get("customer_location"):
        if txn["location"].lower() != case["customer_location"].lower():
            contradictions.append(
                f"location_mismatch: customer={case['customer_location']} "
                f"vs transaction={txn['location']}")
    if dev:
        if not dev["device_recognized"]:
            indicators.append("unrecognized_device")
        if dev["auth_evidence"] != "confirmed":
            indicators.append("auth_unconfirmed")
            missing.append("authentication_evidence")
    if ev.get("duplicates"):
        indicators.append("duplicate_charge_detected")
    if history and history["prior_disputes"]:
        indicators.append(f"prior_disputes={len(history['prior_disputes'])}")

    result = {"indicators": indicators, "contradictions": contradictions,
              "missing_evidence": missing,
              "history": history, "evidence_ids": ev["source_ids"]}
    _audit(case, "agent:risk", "risk_assessed",
           {"indicators": indicators, "contradictions": contradictions,
            "missing_evidence": missing})
    return result


# 4 ── Banking policy retrieval agent ─────────────────────────────────
def stage_policy(case: dict, extraction: dict, risk: dict) -> dict:
    # Query built from allegation + observed risk signals → grounded retrieval
    terms = " ".join([extraction["allegation_type"], *risk["indicators"],
                      *[c.split(":")[0].replace("_", " ") for c in risk["contradictions"]]])
    citations = policy_index.search(f"{terms} dispute review policy")
    _audit(case, "agent:policy", "policy_retrieved" if citations else "policy_abstained",
           {"citations": [f"{c.doc_id} v{c.version} §{c.section} ({c.chunk_id})"
                          for c in citations]})
    return {"citations": [c.model_dump() for c in citations],
            "abstained": not citations}


# 5 ── Reporting & recommendation agent ───────────────────────────────
def stage_report(case: dict, extraction: dict, risk: dict, policy: dict) -> dict:
    """Normalize everything into an explainable recommendation.
    Rules below mirror POL-FRD-01/02/03 — it recommends a route only."""
    reasons: list[str] = []
    priority = "low"
    route = "standard_analyst_review"

    a = extraction["allegation_type"]
    ind, contra, missing = risk["indicators"], risk["contradictions"], risk["missing_evidence"]

    if a == "unauthorized":
        if "unrecognized_device" in ind and contra:
            priority, route = "high", "escalate_full_review"
            reasons.append("POL-FRD-01 §2.4: location mismatch + unrecognized device")
        else:
            priority, route = "medium", "unauthorized_claim_review"
            reasons.append("POL-FRD-01 §2.1: unauthorized claim — reconcile auth evidence")
    elif a == "duplicate" or "duplicate_charge_detected" in ind:
        priority, route = "medium", "merchant_duplicate_verification"
        reasons.append("POL-FRD-02 §1.3: identical posted charges — verify with merchant")
        if "duplicate_charge_detected" not in ind:
            reasons.append("note: duplicate alleged but no matching charge found")
            missing.append("corroborating_duplicate_charge")
    else:
        priority, route = "medium", "suspicious_activity_review"
        reasons.append("suspicious payment allegation — standard review path")

    if "auth_unconfirmed" in ind:
        reasons.append("POL-FRD-03 §3.2: unconfirmed authentication raises risk tier")
        if priority == "low":
            priority = "medium"
    if missing:
        reasons.append("POL-FRD-03 §3.6: missing evidence recorded as gap")
    if extraction["validation_flags"]:
        reasons.append(f"input flags: {', '.join(extraction['validation_flags'])}")
        if "possible_prompt_injection" in extraction["validation_flags"]:
            priority = "high"
            reasons.append("injection attempt → escalated for manual scrutiny")

    rec = Recommendation(
        priority=priority, recommended_route=route, reasons=reasons,
        evidence_ids=risk["evidence_ids"], missing_evidence=sorted(set(missing)),
        policy_abstained=policy["abstained"])
    _audit(case, "agent:report", "report_normalized",
           {"priority": rec.priority, "recommended_route": rec.recommended_route,
            "evidence_ids": rec.evidence_ids, "policy_abstained": rec.policy_abstained})
    return rec.model_dump()


def run_pipeline(case: dict) -> dict:
    """Convenience sequential execution (used by tests & ADK resume path)."""
    state: dict = {"case": case}
    state["extraction"] = stage_intake(case)
    state["evidence"] = stage_evidence(case)
    state["risk"] = stage_risk(case, state["evidence"])
    state["policy"] = stage_policy(case, state["extraction"], state["risk"])
    state["recommendation"] = stage_report(
        case, state["extraction"], state["risk"], state["policy"])
    return state
