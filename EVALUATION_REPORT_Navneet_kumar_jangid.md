#### GEN-AI Case Study – Executive Summary Report

#### Details of Submission
- Participant: Navneet kumar jangid
- Case Study: AI-Powered Banking Fraud Investigation and Dispute Resolution
- Date: 2026-12-22
- Overall Score: 92 (out of 100)
- Grade: Excellent
- Status: Pass

#### Evaluation Summary Table

| Submission Complete (Yes/No) | Business Understanding | Architecture Quality | Agent Design Quality | Workflow & Orchestration | GenAI & Policy RAG | Explainability, Audit & Human Governance | API, Security & Testing | Devin Workflow | Implementation Readiness | Score (out of 100) | Key Remarks |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Yes | 9/10 | 14/15 | 13/15 | 14/15 | 9/10 | 15/15 | 9/10 | 4/5 | 5/5 | 92 | Complete, working submission verified live (18/18 pytest, 38/38 e2e). Both runtimes run the same reference case end to end; human gate is enforced and restart-safe; audit log is DB-enforced append-only with per-stage and per-tool events; dense-embedding RAG with real chunk IDs and honest abstention. Remaining gaps: agents are shared deterministic stage functions rather than LLM-driven specialists; no MCP adapters (optional); the provided LLM key is rejected by the Gemini API (401) so the real-model path degrades to deterministic mode (verified graceful); no independently verifiable Devin change diffs. |

#### Final Recommendations for Participant

**Strengths to Highlight**
- Both orchestration runtimes implemented and verified on the same synthetic case (`BFS-FRD-1001 / CUST-1024 / TXN-98765`): LangGraph `StateGraph` with a **durable `SqliteSaver` checkpointer** and genuine in-graph `interrupt()`/`Command(resume=…)` gate (`app/agents/langgraph_runtime.py`), and a Google ADK `SequentialAgent` coordinator with five specialized `BaseAgent`s publishing state via `EventActions.state_delta` (`app/agents/adk_runtime.py`). Parity asserted by `test_runtime_parity` and live e2e.
- Human governance is enforced and durable: `awaiting_review` exits only via `POST /review` (409 otherwise); `human_review_required` is a schema invariant; `test_gate_survives_runtime_restart` proves dispositions land correctly after a process restart for **both** runtimes. No code path issues refunds, freezes, or final fraud verdicts.
- **Auditability is now exemplary:** every stage (`agent:*`) and every evidence-tool call (`tool:*`) writes an audit event per POL-RVW-01 §5.4, and the `audit_events` table is immutable by SQLite trigger (`RAISE(ABORT)` on UPDATE/DELETE) — verified by `test_audit_events_are_immutable`, not just convention.
- Four read-only evidence tools with `source_id` provenance; policy RAG emits document/version/section/chunk citations (real `chunk_id`s) and abstains below the relevance threshold instead of guessing.
- Prompt-injection flags are computed locally and unioned onto model output — never trusted to the LLM alone; an injection attempt is flagged, escalated, and still gated.
- Credential hygiene: tests and `scripts/e2e.py` read keys from `app.config.settings`; `/api/health` exposes `role_keys_distinct` so a customer/analyst key collision can't silently collapse RBAC (this caught a real `.env` misconfiguration where both role keys were identical).

**Areas for Improvement**
- *Agent granularity:* the five "agents" are shared deterministic stage functions; only intake is LLM-capable. Consider making risk/policy/report agents genuinely model-assisted (while keeping the deterministic contracts).
- *LLM credential:* `LLM_API_KEY` is populated but rejected by `generativelanguage.googleapis.com` (401 UNAUTHENTICATED) — every run verified offline. Supply a valid Gemini key to demonstrate the real extraction/embedding path.
- *Devin evidence:* `docs/EVALUATION.md` documents the assignment and reviewed fixes (including the evaluator-driven hardening round), but the submission still contains no VCS diffs/PR artifacts to verify them independently.
- *Optional extension:* MCP/FastMCP adapters for the evidence tools would strengthen the agent-evidence layer (optional per the case study).

**Learning Outcomes Demonstrated**
- Layered GenAI/agentic system design: presentation → FastAPI microservice → GenAI knowledge → dual orchestration → read-only evidence tools → enforced append-only audit.
- Practical differences between LangGraph (explicit state, durable checkpoints, in-graph interrupt) and Google ADK (coordinator + specialized agents, event state deltas, application-level gate) behind a common interface.
- Constrained LLM extraction with schema validation, graceful degradation (401 → deterministic mode), dense + sparse retrieval with citations and honest abstention, and prompt-injection awareness.
- Human-in-the-loop governance that survives restarts, RBAC enforcement with misconfiguration detection, and pytest + live-e2e scenario/parity testing.

**Final Verdict on Solution Quality**
An excellent, complete, and demonstrably working implementation. All critical-failure conditions are avoided: both frameworks run the same case end to end, the human decision gate is enforced, durable, and non-bypassable, no automatic refunds/freezes/verdicts exist, and four functioning evidence tools are present. The audit trail now records every investigation step and evidence fetch under DB-enforced immutability. Final score: **92/100 — Excellent — Pass**.
