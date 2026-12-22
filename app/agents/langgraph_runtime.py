"""LangGraph runtime — explicit state graph, durable SQLite checkpointer,
and a real human-review interrupt between recommendation and disposition."""
import sqlite3
from typing import Any, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from .. import db
from ..config import settings
from . import stages


class InvestigationState(TypedDict, total=False):
    case: dict
    extraction: dict
    evidence: dict
    risk: dict
    policy: dict
    recommendation: dict
    review: dict            # filled by the analyst through the interrupt


def _build_graph():
    """intake → evidence → risk → policy → report → ⟨human interrupt⟩ → finalize"""
    g = StateGraph(InvestigationState)

    g.add_node("intake", lambda s: {"extraction": stages.stage_intake(s["case"])})
    g.add_node("evidence", lambda s: {"evidence": stages.stage_evidence(s["case"])})
    g.add_node("risk", lambda s: {"risk": stages.stage_risk(s["case"], s["evidence"])})
    g.add_node("policy", lambda s: {"policy": stages.stage_policy(
        s["case"], s["extraction"], s["risk"])})
    g.add_node("report", lambda s: {
        "recommendation": stages.stage_report(s["case"], s["extraction"], s["risk"], s["policy"])})

    def human_review(s: InvestigationState):
        # Graph pauses here until the API resumes it with the analyst review
        review = interrupt({"awaiting": "analyst_disposition"})
        return {"review": review}

    def finalize(s: InvestigationState):
        decision = s["review"]
        return {"case": {**s["case"], "final_route": decision.get("final_route")
                         or s["recommendation"]["recommended_route"],
                         "review": decision}}

    g.add_node("human_review", human_review)
    g.add_node("finalize", finalize)

    g.add_edge(START, "intake")
    for a, b in (("intake", "evidence"), ("evidence", "risk"),
                 ("risk", "policy"), ("policy", "report"), ("report", "human_review")):
        g.add_edge(a, b)
    g.add_edge("human_review", "finalize")
    g.add_edge("finalize", END)
    return g


class LangGraphRuntime:
    """Implements the InvestigationRuntime interface via LangGraph."""

    name = "langgraph"

    def __init__(self):
        # Durable checkpointer — paused runs survive process restarts so the
        # human gate can always be resumed from its checkpoint.
        conn = sqlite3.connect(f"{settings.DB_PATH}.checkpoints.db",
                               check_same_thread=False)
        self.graph = _build_graph().compile(checkpointer=SqliteSaver(conn))

    @staticmethod
    def _cfg(case_id: str) -> dict:
        return {"configurable": {"thread_id": case_id}}

    def investigate(self, case: dict) -> dict:
        """Run until the human_review interrupt; returns the paused state."""
        state = self.graph.invoke({"case": case}, config=self._cfg(case["case_id"]))
        return state

    def resume(self, case_id: str, review: dict) -> dict:
        """Deliver the analyst disposition through the interrupt and finish.
        If no checkpoint exists (e.g. checkpoint store was reset), rebuild the
        finalize output from the persisted pre-gate case state — the gate is
        still only reachable via POST /review with analyst credentials."""
        cfg = self._cfg(case_id)
        if self.graph.get_state(cfg).values:
            return self.graph.invoke(Command(resume=review), config=cfg)
        stored = db.store.get_case(case_id) or {}
        rec = stored.get("recommendation") or {}
        return {**stored, "review": review,
                "case": {**stored,
                         "final_route": review.get("final_route")
                         or rec.get("recommended_route"),
                         "review": review}}
