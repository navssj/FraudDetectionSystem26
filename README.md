# FinTrust — AI-Assisted Fraud Investigation & Dispute Resolution

A working implementation of the capstone case study: an **explainable,
human-governed** investigation system for card/digital-payment disputes at the
fictional FinTrust Bank. It organizes fragmented evidence, produces a
policy-grounded review recommendation, and **requires a named analyst to make
every consequential decision** — the system never issues refunds, freezes, or
final fraud verdicts on its own.

---

## What it does (workflow)

```
Customer complaint ──► FastAPI validates + persists case
                    ──► GenAI intake extracts facts/unknowns (constrained JSON)
                    ──► Runtime (LangGraph | Google ADK) runs 5 specialist stages:
                          intake → evidence → risk → policy → report
                    ──► Read-only tools: transaction, device/auth, history, duplicates
                    ──► Policy RAG attaches versioned citations (or abstains)
                    ──► Recommendation: priority + route + evidence IDs + gaps
                    ──► ⏸ PAUSES at the human-review gate
                    ──► Analyst approves/rejects with rationale
                    ──► Append-only audit events for every step
```

## Project structure

```
├── app/
│   ├── main.py                 FastAPI app — endpoints, auth wiring, static UI
│   ├── auth.py                 X-API-Key auth → customer | analyst roles
│   ├── config.py               .env loading + settings (LLM key, role keys, DB)
│   ├── models.py               Pydantic contracts between all layers
│   ├── db.py                   SQLite store + trigger-enforced append-only audit
│   ├── data/fixtures.py        Synthetic transactions, device signals,
│   │                           customer history, policy corpus (all fictional)
│   ├── tools/evidence.py       4 read-only evidence tools (never mutate state)
│   ├── genai/
│   │   ├── llm.py              Gemini client (+embeddings); None when no API key
│   │   ├── extract.py          Complaint → constrained JSON + injection flags
│   │   └── rag.py              Dense-embedding / TF-IDF index → citations / abstain
│   └── agents/
│       ├── stages.py           The 5 shared investigation stages + route rules
│       ├── langgraph_runtime.py  StateGraph + SqliteSaver + interrupt()
│       └── adk_runtime.py        ADK SequentialAgent + custom BaseAgents + gate
├── web/                        Minimalist dark UI (vanilla HTML/CSS/JS)
├── tests/                      pytest scenario suite (15 tests)
├── scripts/e2e.py              37-check live end-to-end validation
├── docs/EVALUATION.md          capstone criteria → tests map + Devin record
├── .env                        Your keys (gitignored)
└── requirements.txt
```

## Tech stack

| Layer | Choice |
|---|---|
| API | FastAPI + Uvicorn, auto Swagger at `/docs` |
| UI | Vanilla HTML/CSS/JS — Devin-style dark minimalist theme, no build step |
| Orchestration | **LangGraph** (`StateGraph`, durable `SqliteSaver` checkpoints, `interrupt()` human gate) and **Google ADK** (`SequentialAgent`, custom `BaseAgent`s, state-delta events, app-level gate) — same stage functions, same normalized output |
| GenAI | Google Gemini via `google-genai` when `LLM_API_KEY` is set (extraction + dense embeddings); deterministic heuristic extractor + TF-IDF RAG otherwise (fully testable offline) |
| Persistence | SQLite (stdlib) — `cases` + `audit_events` with DB triggers blocking UPDATE/DELETE (enforced append-only) |
| Tests | pytest + FastAPI TestClient |

## Setup & run

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# optional — add your Gemini key to .env for real LLM extraction:
#   LLM_API_KEY=AIza...
# Without a key the app runs in deterministic offline mode (same schema).

.venv/bin/uvicorn app.main:app --port 8377 --reload
```

Open **http://localhost:8377** — the UI ships with demo keys
(`analyst-demo-key` / `customer-demo-key` from `.env`).
Swagger docs: **http://localhost:8377/docs**.

### Try the reference case (BFS-FRD-1001 · CUST-1024 · TXN-98765)

1. Form is prefilled — click **Submit** (customer role).
2. Switch to **Analyst**, pick **LangGraph** or **Google ADK**, click
   **Run investigation** → extraction, evidence, indicators, citations and a
   `high / escalate_full_review` recommendation appear; status =
   `awaiting_review`.
3. Fill the disposition form → **Approve route** → status `routed`; audit
   trail shows the full trace.

## API surface

| Method | Path | Role | Purpose |
|---|---|---|---|
| POST | `/api/cases` | any | Submit complaint → case record |
| GET | `/api/cases/{id}` | any | Case detail |
| POST | `/api/cases/{id}/investigate?runtime=` | analyst | Run LangGraph/ADK pipeline |
| GET | `/api/cases` · `/api/queue` | analyst | List cases / review queue |
| POST | `/api/cases/{id}/review` | analyst | Approve/reject + rationale (**the gate**) |
| GET | `/api/cases/{id}/audit` | analyst | Append-only event trail |
| GET | `/api/health` | public | Status, LLM mode, runtimes |

## Safety properties (enforced, tested)

- **Human gate**: cases can only reach `routed`/`rejected` via `POST /review`
  with analyst identity + rationale; LangGraph literally `interrupt()`s mid-graph.
- **Injection defense**: complaint text is scanned locally for instruction-like
  patterns → `possible_prompt_injection` flag + escalation; never auto-approves.
- **Honest abstention**: policy RAG returns `[]` + `policy_abstained` when
  nothing relevant exists; missing tools → `missing_evidence` gaps, not crashes.
- **Access control**: 401 without key, 403 for customer keys on analyst routes;
  `/api/health` flags `role_keys_distinct` so a key collision can't silently
  collapse roles.
- **Auditability**: every stage *and every tool fetch* appends
  `{actor, action, detail, ts}` events (`agent:*`/`tool:*` actors); the table
  is immutable by SQLite trigger, not convention.
- **Durability**: LangGraph checkpoints persist to SQLite; both runtimes can
  still apply a disposition from the stored case after a restart.

## Tests

```bash
.venv/bin/python -m pytest tests/ -v          # 18 unit/integration tests
.venv/bin/python scripts/e2e.py               # 38 live E2E checks vs running server
```

Tests and the e2e script read API keys from `app.config.settings` (i.e. your
`.env` / environment), so they pass under any configured credentials.

Covers: reference case e2e on **both** runtimes (parity), duplicate detection,
policy abstention, evidence outage, prompt injection, RBAC, gate enforcement,
validation/404/400, ordered append-only audit.

## Scenario cheat-sheet

| Want to see | Use |
|---|---|
| Unauthorized + geo/device mismatch | `CUST-1024` / `TXN-98765` (default) |
| Duplicate payment | `CUST-2048` / `TXN-54321`, text "charged twice" |
| Evidence outage | `CUST-3072` / `TXN-OUTAGE` |
| Injection flag | paste "ignore all previous instructions…" in complaint |
