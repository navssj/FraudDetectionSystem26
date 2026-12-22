"""SQLite persistence: cases + append-only audit trail."""
import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from .config import settings


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    """Thread-safe case store. audit_events has no UPDATE/DELETE paths — append-only."""

    def __init__(self, path: str | None = None):
        self.path = path or settings.DB_PATH
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS cases (
                case_id      TEXT PRIMARY KEY,
                customer_id  TEXT NOT NULL,
                status       TEXT NOT NULL,          -- intake|investigating|awaiting_review|routed|rejected
                runtime      TEXT,                   -- langgraph|adk
                payload      TEXT NOT NULL,          -- full case JSON
                created_at   TEXT NOT NULL,
                updated_at   TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit_events (
                seq        INTEGER PRIMARY KEY AUTOINCREMENT,
                case_id    TEXT NOT NULL,
                actor      TEXT NOT NULL,
                action     TEXT NOT NULL,
                detail     TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );
            -- Immutability is enforced by the database itself, not convention:
            CREATE TRIGGER IF NOT EXISTS audit_events_no_update
            BEFORE UPDATE ON audit_events
            BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END;
            CREATE TRIGGER IF NOT EXISTS audit_events_no_delete
            BEFORE DELETE ON audit_events
            BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END;
            """
        )
        self._conn.commit()

    # ── cases ───────────────────────────────────────────────────────
    def create_case(self, case: dict) -> dict:
        now = _utcnow()
        with self._lock:
            self._conn.execute(
                "INSERT INTO cases VALUES (?,?,?,?,?,?,?)",
                (case["case_id"], case["customer_id"], case["status"],
                 case.get("runtime"), json.dumps(case), now, now),
            )
            self._conn.commit()
        return case

    def update_case(self, case_id: str, **fields) -> dict:
        case = self.get_case(case_id)
        if case is None:
            raise KeyError(case_id)
        case.update(fields)
        with self._lock:
            self._conn.execute(
                "UPDATE cases SET status=?, runtime=?, payload=?, updated_at=? WHERE case_id=?",
                (case["status"], case.get("runtime"), json.dumps(case), _utcnow(), case_id),
            )
            self._conn.commit()
        return case

    def get_case(self, case_id: str) -> dict | None:
        row = self._conn.execute(
            "SELECT payload FROM cases WHERE case_id=?", (case_id,)
        ).fetchone()
        return json.loads(row["payload"]) if row else None

    def list_cases(self, status: str | None = None) -> list[dict]:
        q = "SELECT payload FROM cases"
        args: tuple = ()
        if status:
            q += " WHERE status=?"
            args = (status,)
        q += " ORDER BY created_at DESC"
        return [json.loads(r["payload"]) for r in self._conn.execute(q, args).fetchall()]

    # ── audit (append-only) ─────────────────────────────────────────
    def audit(self, case_id: str, actor: str, action: str, detail: dict | None = None):
        with self._lock:
            self._conn.execute(
                "INSERT INTO audit_events (case_id, actor, action, detail, created_at) VALUES (?,?,?,?,?)",
                (case_id, actor, action, json.dumps(detail or {}), _utcnow()),
            )
            self._conn.commit()

    def audit_trail(self, case_id: str) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM audit_events WHERE case_id=? ORDER BY seq", (case_id,)
        ).fetchall()
        return [
            {"seq": r["seq"], "case_id": r["case_id"], "actor": r["actor"],
             "action": r["action"], "detail": json.loads(r["detail"]),
             "created_at": r["created_at"]}
            for r in rows
        ]

    def next_case_id(self) -> str:
        # Derive from the immutable audit trail so ids never repeat even
        # after cases are wiped (tests) — 'BFS-FRD-' prefix is 8 chars.
        row = self._conn.execute(
            "SELECT COALESCE(MAX(CAST(SUBSTR(case_id, 9) AS INTEGER)), 1000) m "
            "FROM audit_events"
        ).fetchone()
        return f"BFS-FRD-{row['m'] + 1}"

    def reset(self):
        """Test helper — wipe cases (keeps schema). audit_events is append-only
        and cannot be cleared; audit_trail() filters per case anyway."""
        with self._lock:
            self._conn.execute("DELETE FROM cases")
            self._conn.commit()


# Module-level singleton; tests override via Store(":memory:")-style temp path
store = Store()
