"""Read-only evidence tools — the only data access the agents are allowed.

Each tool returns its payload plus a `source_id` so reports can cite where
every fact came from. Tools never mutate state.
"""
from ..data import fixtures
from ..models import EvidenceUnavailable


def get_transaction(txn_id: str) -> dict:
    """Tool 1 — transaction detail lookup."""
    txn = fixtures.TRANSACTIONS.get(txn_id)
    if txn is None:
        raise EvidenceUnavailable(f"transaction {txn_id} not found")
    if txn.get("_service_down"):                     # outage simulation hook
        raise EvidenceUnavailable(f"transaction service unavailable for {txn_id}")
    out = {k: v for k, v in txn.items() if not k.startswith("_")}
    out["source_id"] = f"txn-svc/{txn_id}"
    return out


def get_device_signals(txn_id: str) -> dict:
    """Tool 2 — device recognition + authentication evidence."""
    sig = fixtures.DEVICE_SIGNALS.get(txn_id)
    if sig is None:
        raise EvidenceUnavailable(f"no device signals for {txn_id}")
    return {**sig, "source_id": f"device-svc/{txn_id}"}


def get_customer_history(customer_id: str) -> dict:
    """Tool 3 — prior disputes and verified confirmations."""
    hist = fixtures.CUSTOMER_HISTORY.get(customer_id)
    if hist is None:
        raise EvidenceUnavailable(f"no history for {customer_id}")
    return {**hist, "source_id": f"history-svc/{customer_id}"}


def find_duplicate_transactions(txn_id: str) -> list[dict]:
    """Tool 4 — look for posted charges with identical amount/merchant."""
    txn = fixtures.TRANSACTIONS.get(txn_id)
    if txn is None or txn.get("_service_down"):
        raise EvidenceUnavailable(f"transaction service unavailable for {txn_id}")
    dupes = [
        {k: v for k, v in t.items() if not k.startswith("_")}
        for t in fixtures.TRANSACTIONS.values()
        if t["txn_id"] != txn_id and not t.get("_service_down")
        and t["customer_id"] == txn["customer_id"]
        and t["amount"] == txn["amount"]
        and t["merchant"] == txn["merchant"]
    ]
    for d in dupes:
        d["source_id"] = f"txn-svc/{d['txn_id']}"
    return dupes
