"""FinTrust Bank — AI-assisted fraud investigation API.

Layers: FastAPI microservice → GenAI intake/RAG → LangGraph|ADK runtimes →
read-only evidence tools → mandatory analyst gate → append-only audit.
"""
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from . import db
from .agents.adk_runtime import ADKRuntime
from .agents.langgraph_runtime import LangGraphRuntime
from .auth import require_analyst, require_user
from .config import settings
from .genai.llm import llm_status
from .models import ComplaintIn, ReviewIn

app = FastAPI(title="FinTrust Fraud Investigation", version="1.0.0")

# Both orchestration runtimes share one interface — pick per investigation
RUNTIMES = {"langgraph": LangGraphRuntime(), "adk": ADKRuntime()}
WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def _get_case_or_404(case_id: str) -> dict:
    case = db.store.get_case(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="case not found")
    return case


# ── Intake (customer + analyst) ──────────────────────────────────────
@app.post("/api/cases", status_code=201)
def create_case(body: ComplaintIn, role: str = Depends(require_user)):
    """Submit a dispute complaint; a case record is created and audited."""
    case = {
        "case_id": db.store.next_case_id(),
        "customer_id": body.customer_id,
        "transaction_id": body.transaction_id,
        "complaint_text": body.complaint_text,
        "customer_location": body.customer_location,
        "allegation_hint": body.allegation_hint,
        "status": "intake",
        "runtime": None,
    }
    db.store.create_case(case)
    db.store.audit(case["case_id"], f"user:{body.customer_id}", "case_created",
                   {"transaction_id": body.transaction_id})
    return case


@app.get("/api/cases/{case_id}")
def get_case(case_id: str, role: str = Depends(require_user)):
    return _get_case_or_404(case_id)


# ── Investigation (analyst) ──────────────────────────────────────────
@app.post("/api/cases/{case_id}/investigate")
def investigate(case_id: str, runtime: str = Query(default="langgraph"),
                role: str = Depends(require_analyst)):
    """Run the selected orchestration runtime; pauses at the human gate."""
    rt = RUNTIMES.get(runtime)
    if rt is None:
        raise HTTPException(400, f"unknown runtime '{runtime}'")
    case = _get_case_or_404(case_id)
    if case["status"] not in ("intake", "investigating"):
        raise HTTPException(409, f"case is {case['status']} — cannot re-investigate")

    db.store.update_case(case_id, status="investigating", runtime=runtime)
    db.store.audit(case_id, "system", "investigation_started", {"runtime": runtime})
    state = rt.investigate(case)                       # pauses at review gate
    db.store.update_case(
        case_id, status="awaiting_review", runtime=runtime,
        extraction=state["extraction"], evidence=state["evidence"],
        risk=state["risk"], policy=state["policy"],
        recommendation=state["recommendation"])
    db.store.audit(case_id, f"runtime:{runtime}", "recommendation_ready",
                   {"route": state["recommendation"]["recommended_route"],
                    "priority": state["recommendation"]["priority"]})
    return db.store.get_case(case_id)


# ── Review queue + disposition (analyst) ─────────────────────────────
@app.get("/api/queue")
def review_queue(role: str = Depends(require_analyst)):
    return db.store.list_cases(status="awaiting_review")


@app.get("/api/cases")
def list_cases(role: str = Depends(require_analyst)):
    return db.store.list_cases()


@app.post("/api/cases/{case_id}/review")
def review(case_id: str, body: ReviewIn, role: str = Depends(require_analyst)):
    """The enforced human gate — the only way a case leaves awaiting_review."""
    case = _get_case_or_404(case_id)
    if case["status"] != "awaiting_review":
        raise HTTPException(409, f"case is '{case['status']}', not awaiting review")
    rt = RUNTIMES[case["runtime"]]
    final = rt.resume(case_id, body.model_dump())      # resumes interrupted run
    status = "routed" if body.decision == "approve" else "rejected"
    db.store.update_case(
        case_id, status=status, review=body.model_dump(),
        final_route=final["case"].get("final_route"))
    db.store.audit(case_id, f"analyst:{body.analyst_id}", "disposition_recorded",
                   {"decision": body.decision, "route": final["case"].get("final_route")})
    return db.store.get_case(case_id)


# ── Audit + meta ──────────────────────────────────────────────────────
@app.get("/api/cases/{case_id}/audit")
def audit(case_id: str, role: str = Depends(require_analyst)):
    _get_case_or_404(case_id)
    return db.store.audit_trail(case_id)


@app.get("/api/health")
def health():
    return {"status": "ok", "llm": llm_status(), "runtimes": list(RUNTIMES),
            "role_keys_distinct": settings.role_keys_distinct}


# ── Static UI ─────────────────────────────────────────────────────────
@app.get("/", include_in_schema=False)
def index():
    return FileResponse(WEB_DIR / "index.html")


app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
