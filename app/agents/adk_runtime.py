"""Google ADK runtime — a SequentialAgent coordinator running five
specialized deterministic agents, with an application-level approval gate
(the review endpoint applies the analyst disposition after the run)."""
from typing import AsyncGenerator

from google.adk.agents import BaseAgent, SequentialAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from .. import db
from . import stages


def _emit(agent: str, key: str, result: dict, note: str) -> Event:
    """ADK persists state through event state deltas — the canonical way
    for custom agents to publish structured outputs."""
    return Event(author=agent,
                 content=types.Content(parts=[types.Part(text=note)]),
                 actions=EventActions(state_delta={key: result}))


class IntakeAgent(BaseAgent):
    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        r = stages.stage_intake(ctx.session.state["case"])
        yield _emit(self.name, "extraction", r, "intake complete")


class EvidenceAgent(BaseAgent):
    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        r = stages.stage_evidence(ctx.session.state["case"])
        yield _emit(self.name, "evidence", r, "evidence collected")


class RiskAgent(BaseAgent):
    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        st = ctx.session.state
        yield _emit(self.name, "risk", stages.stage_risk(st["case"], st["evidence"]),
                    "risk assessed")


class PolicyAgent(BaseAgent):
    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        st = ctx.session.state
        yield _emit(self.name, "policy",
                    stages.stage_policy(st["case"], st["extraction"], st["risk"]),
                    "policy retrieved")


class ReportAgent(BaseAgent):
    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        st = ctx.session.state
        r = stages.stage_report(st["case"], st["extraction"], st["risk"], st["policy"])
        yield _emit(self.name, "recommendation", r, "report ready — awaiting human gate")


class ADKRuntime:
    """Implements the InvestigationRuntime interface via Google ADK."""

    name = "adk"

    def __init__(self):
        # Coordinator + specialized agents, mirroring the capstone's ADK shape
        coordinator = SequentialAgent(
            name="fintrust_investigation",
            sub_agents=[
                IntakeAgent(name="complaint_intake"),
                EvidenceAgent(name="evidence_collector"),
                RiskAgent(name="risk_indicator"),
                PolicyAgent(name="policy_retrieval"),
                ReportAgent(name="reporting_recommendation"),
            ],
        )
        self._sessions = InMemorySessionService()
        self._runner = Runner(
            agent=coordinator, app_name="fintrust", session_service=self._sessions)
        self._pending: dict[str, dict] = {}      # paused pre-gate states

    async def investigate_async(self, case: dict) -> dict:
        # ADK assigns the session id; we key our gate state by case id
        session = await self._sessions.create_session(
            app_name="fintrust", user_id=case["customer_id"],
            state={"case": case})
        kickoff = types.Content(role="user", parts=[types.Part(text="begin investigation")])
        async for _ in self._runner.run_async(
                user_id=case["customer_id"], session_id=session.id,
                new_message=kickoff):
            pass                                        # drain the event stream
        session = await self._sessions.get_session(
            app_name="fintrust", user_id=case["customer_id"], session_id=session.id)
        state = dict(session.state)
        self._pending[case["case_id"]] = state           # application-level gate
        return state

    def investigate(self, case: dict) -> dict:
        import asyncio
        return asyncio.run(self.investigate_async(case))

    def resume(self, case_id: str, review: dict) -> dict:
        """Approval gate: apply the analyst disposition to the paused run.
        Falls back to the persisted pre-gate case state so dispositions still
        land correctly after a process restart."""
        state = self._pending.get(case_id)
        if state is None:
            stored = db.store.get_case(case_id) or {}
            state = {k: stored.get(k) for k in
                     ("extraction", "evidence", "risk", "policy", "recommendation")}
            state["case"] = stored
        rec = state.get("recommendation") or {}
        return {**state,
                "review": review,
                "case": {**state.get("case", {}),
                         "final_route": review.get("final_route")
                         or rec.get("recommended_route"),
                         "review": review}}
