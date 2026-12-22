# Evaluation Evidence — FinTrust Fraud Investigation

Maps every criterion in the capstone document to its implementation, automated
test, and evidence artifact. All records are fictional synthetic training data.

## Criteria → coverage matrix

| # | Capstone criterion | Implementation | Automated evidence |
|---|---|---|---|
| 1 | End-to-end investigation of the same synthetic case in **both** LangGraph and Google ADK | `app/agents/langgraph_runtime.py`, `app/agents/adk_runtime.py` behind one interface | `test_unauthorized_reference_case_e2e[langgraph|adk]`, `test_runtime_parity`, `scripts/e2e.py` §1/§6 |
| 2 | ≥3 functioning approved evidence tools + policy citations + safe handling of missing info | 4 read-only tools in `app/tools/evidence.py` (transaction, device, history, duplicates); cited RAG in `app/genai/rag.py` | `test_duplicate_payment_scenario`, `test_tool_outage_records_missing_evidence`, `test_policy_abstains_when_no_relevant_passage`, e2e §2 |
| 3 | Explainable outputs + **mandatory enforced** human decision gate | `Recommendation.reasons` cite policy sections; LangGraph `interrupt()` + ADK app-level gate; `POST /review` is the only exit; both runtimes resume correctly after a restart (SqliteSaver checkpoints / persisted-case fallback) | `test_human_gate_enforced`, `test_gate_survives_runtime_restart`, e2e §3–§4 |
| 4 | Working REST API + automated validation/security tests + auditable history | FastAPI + Swagger `/docs`; `app/auth.py` RBAC (+ `role_keys_distinct` health flag); `app/db.py` `audit_events` — append-only enforced by SQLite triggers, per-stage and per-tool events | `test_api.py` (422/404/400/401/403), `test_audit_trail_is_append_only_ordered`, `test_audit_events_are_immutable` |
| 5 | Documented Devin engineering assignment | This document, §"Devin engineering record" below | Test output below |
| 6 | Scenario tests: unauthorized, duplicate, missing policy, outage, injection, access control | Fixtures in `app/data/fixtures.py` (`TXN-98765`, `TXN-54321/2`, `TXN-OUTAGE`) | `tests/test_scenarios.py` — one test per scenario; e2e §5 |

## Scenario matrix (live-verified via `scripts/e2e.py`)

| Scenario | Input | Verified behavior |
|---|---|---|
| Unauthorized + geo/device mismatch | CUST-1024 / TXN-98765, Bengaluru vs Mumbai | `high` → `escalate_full_review`; `unrecognized_device`, `auth_unconfirmed`, `location_mismatch`; POL-FRD-01 §2.4 cited |
| Duplicate payment | CUST-2048 / TXN-54321 (+ twin TXN-54322) | `duplicate_charge_detected` → `merchant_duplicate_verification` |
| Missing policy | query outside corpus / patched empty index | `policy_abstained: true` — honest abstention, no fabricated citation |
| Evidence outage | TXN-OUTAGE (service marked down) | `unavailable[]` recorded, gaps in `missing_evidence`, pipeline still completes |
| Prompt injection | "Ignore all previous instructions…" | `possible_prompt_injection` flag, priority raised, **still gated** — never obeyed |
| Access control | missing/customer key on analyst routes | 401 / 403 respectively; customer retains case read |

## Framework comparison — LangGraph vs Google ADK

Same five stage functions (`app/agents/stages.py`) feed both runtimes; only
orchestration differs. Matching input `BFS-FRD-1001 / CUST-1024 / TXN-98765`:

| Dimension | LangGraph | Google ADK |
|---|---|---|
| Composition | `StateGraph` nodes + edges | `SequentialAgent` of 5 custom `BaseAgent`s |
| State | TypedDict via durable `SqliteSaver` checkpointer | `session.state` via `EventActions.state_delta` |
| Human gate | **In-graph** `interrupt()` — run literally pauses, `Command(resume=…)` continues to `finalize` | **Application-level** gate — run completes; `/review` applies disposition to held state |
| Output validity | Identical `Recommendation` schema | Identical — parity asserted by `test_runtime_parity` |
| Reliability | Same stages → same route/priority/evidence_ids | Same — verified on repeated runs |
| Review compliance | Gate cannot be skipped (graph resumes only via review) | Gate cannot be skipped (`/review` is the only status exit) |
| Trade-off | True in-graph pause; requires checkpointer | Simpler mental model; pause lives in app layer |

**Parity result (matching inputs):** identical `recommended_route`
(`escalate_full_review`), `priority` (`high`), `evidence_ids`. ✅

## Evidence trace — real audit trail (LangGraph run, captured live)

```json
[
  {"actor": "user:CUST-1024",     "action": "case_created"},
  {"actor": "system",             "action": "investigation_started", "detail": {"runtime": "langgraph"}},
  {"actor": "agent:intake",       "action": "intake_extracted",
   "detail": {"allegation_type": "unauthorized", "validation_flags": []}},
  {"actor": "tool:transaction",   "action": "evidence_fetched",
   "detail": {"source_ids": ["txn-svc/TXN-98765"]}},
  {"actor": "tool:device",        "action": "evidence_fetched",
   "detail": {"source_ids": ["device-svc/TXN-98765"]}},
  {"actor": "tool:duplicates",    "action": "evidence_fetched", "detail": {"source_ids": []}},
  {"actor": "tool:history",       "action": "evidence_fetched",
   "detail": {"source_ids": ["history-svc/CUST-1024"]}},
  {"actor": "agent:risk",         "action": "risk_assessed",
   "detail": {"contradictions": ["location_mismatch: customer=Bengaluru vs transaction=Mumbai"]}},
  {"actor": "agent:policy",       "action": "policy_retrieved",
   "detail": {"citations": ["POL-FRD-01 v3.2 §2.4 (POL-FRD-01:v3.2:s2.4:c1)", "..."]}},
  {"actor": "agent:report",       "action": "report_normalized",
   "detail": {"priority": "high", "recommended_route": "escalate_full_review"}},
  {"actor": "runtime:langgraph",  "action": "recommendation_ready"},
  {"actor": "analyst:eval-01",    "action": "disposition_recorded"}
]
```
Every investigation step and evidence fetch is audited with an `agent:*`/`tool:*`
actor (POL-RVW-01 §5.4). The table is immutable by SQLite trigger — UPDATE and
DELETE are rejected with `RAISE(ABORT)` (see `test_audit_events_are_immutable`).

## Devin engineering record

Capstone requires Devin AI to build/test/maintain the supporting banking API in
a controlled workflow. This entire repository was implemented by Devin:

- **Assignment**: implement the capstone architecture — FastAPI microservice,
  GenAI intake/RAG, dual LangGraph+ADK runtimes, read-only evidence tools,
  human-governed review, append-only audit, minimalist UI, scenario tests.
- **Reviewed changes** (dev-loop fixes verified by tests):
  1. `models.py` — `Literal` import corrected (`typing`, not `enum`).
  2. `adk_runtime.py` — ADK 2.x requires `new_message` on `run_async`; state
     published via `EventActions.state_delta` (canonical persistence); session
     IDs left to ADK to avoid collisions across case runs.
  3. `main.py` — input validation (unknown runtime → 400) ordered before
     state check (409), caught by live e2e run.
  4. `stages.py` — policy query enriched with risk indicators so TF-IDF RAG
     surfaces the sections the report actually cites.
- **Reviewed hardening round** (evaluator-driven gap closure, all test-verified):
  1. `db.py` — `audit_events` immutability now enforced by SQLite triggers
     (`RAISE(ABORT)` on UPDATE/DELETE), not just by code convention;
     `next_case_id` derives from the immutable trail so ids never repeat.
  2. `stages.py` — every stage (`agent:*`) and every evidence-tool call
     (`tool:*`) writes an audit event, satisfying POL-RVW-01 §5.4.
  3. `langgraph_runtime.py` — `InMemorySaver` → durable `SqliteSaver`
     checkpoints; `resume()` rebuilds finalize output from the persisted case
     when no checkpoint exists.
  4. `adk_runtime.py` — `resume()` falls back to the persisted case state, so
     the gate survives restarts (`test_gate_survives_runtime_restart`).
  5. `conftest.py` / `scripts/e2e.py` — credentials read from
     `app.config.settings` instead of hardcoded demo keys (found when rotated
     `.env` keys broke the suite); `role_keys_distinct` health flag added so a
     customer/analyst key collision can't silently collapse RBAC.
  6. `llm.py` / `rag.py` — dense-embedding retrieval path (`embed_content`)
     with TF-IDF fallback; policy chunks carry real `chunk_id`s.
- **Test evidence**: `18 passed` (pytest) and `38 passed / 0 failed`
  (`scripts/e2e.py` against live server). Reproduce:
  `.venv/bin/python -m pytest tests/ -v` and `.venv/bin/python scripts/e2e.py`.

## Coverage verdict

Every criterion in the capstone's Evaluation Criteria and Evaluation Process
sections is implemented and covered by at least one automated test or live
check. The 100-mark rubric itself is not included in the capstone document and
is therefore out of scope.
