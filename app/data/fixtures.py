"""Synthetic reference data — all records are fictional training data."""

# ── Transactions ────────────────────────────────────────────────────
TRANSACTIONS: dict[str, dict] = {
    # Reference case: disputed ₹45,000 online card payment (capstone fixture)
    "TXN-98765": {
        "txn_id": "TXN-98765", "customer_id": "CUST-1024",
        "amount": 45000.00, "currency": "INR", "channel": "online_card",
        "merchant": "NovaMart Electronics", "location": "Mumbai",
        "timestamp": "2026-12-18T21:43:00+05:30", "status": "posted",
    },
    # Duplicate-payment scenario: two identical charges minutes apart
    "TXN-54321": {
        "txn_id": "TXN-54321", "customer_id": "CUST-2048",
        "amount": 1299.00, "currency": "INR", "channel": "pos_card",
        "merchant": "Cafe Meridian", "location": "Chennai",
        "timestamp": "2026-12-19T09:02:11+05:30", "status": "posted",
    },
    "TXN-54322": {
        "txn_id": "TXN-54322", "customer_id": "CUST-2048",
        "amount": 1299.00, "currency": "INR", "channel": "pos_card",
        "merchant": "Cafe Meridian", "location": "Chennai",
        "timestamp": "2026-12-19T09:02:47+05:30", "status": "posted",
    },
    # Outage scenario: backing transaction service is marked down
    "TXN-OUTAGE": {
        "txn_id": "TXN-OUTAGE", "customer_id": "CUST-3072",
        "amount": 8999.00, "currency": "INR", "channel": "upi",
        "merchant": "SkyWire Telecom", "location": "Pune",
        "timestamp": "2026-12-20T14:10:00+05:30", "status": "posted",
        "_service_down": True,   # simulates an unavailable evidence service
    },
}

# ── Device / authentication signals ────────────────────────────────
DEVICE_SIGNALS: dict[str, dict] = {
    "TXN-98765": {
        "device_recognized": False, "device_id": "dev-unknown-7f3a",
        "auth_evidence": "unconfirmed",   # OTP/PIN verification not yet confirmed
        "login_timestamp": None,
    },
    "TXN-54321": {
        "device_recognized": True, "device_id": "dev-cust2048-phone",
        "auth_evidence": "confirmed", "login_timestamp": "2026-12-19T08:55:02+05:30",
    },
    "TXN-54322": {
        "device_recognized": True, "device_id": "dev-cust2048-phone",
        "auth_evidence": "confirmed", "login_timestamp": "2026-12-19T09:02:30+05:30",
    },
}

# ── Customer history ────────────────────────────────────────────────
CUSTOMER_HISTORY: dict[str, dict] = {
    "CUST-1024": {
        "customer_id": "CUST-1024", "tenure_years": 6,
        "prior_disputes": [{"case_id": "BFS-FRD-0917", "outcome": "customer_favored"}],
        "verified_confirmations": [],     # no confirmed OK for TXN-98765
        "reported_location": "Bengaluru",
    },
    "CUST-2048": {
        "customer_id": "CUST-2048", "tenure_years": 2,
        "prior_disputes": [], "verified_confirmations": [],
        "reported_location": "Chennai",
    },
    "CUST-3072": {
        "customer_id": "CUST-3072", "tenure_years": 1,
        "prior_disputes": [], "verified_confirmations": [],
        "reported_location": "Pune",
    },
}

# ── Policy corpus (synthetic FinTrust documents, chunked for RAG) ──
POLICY_CHUNKS: list[dict] = [
    {"doc_id": "POL-FRD-01", "version": "3.2", "section": "2.1",
     "chunk_id": "POL-FRD-01:v3.2:s2.1:c1",
     "passage": "Unauthorized card transactions: provisional credit may be recommended "
                "only after device and authentication evidence is reconciled. An analyst "
                "must confirm the customer did not authorize the payment."},
    {"doc_id": "POL-FRD-01", "version": "3.2", "section": "2.4",
     "chunk_id": "POL-FRD-01:v3.2:s2.4:c1",
     "passage": "When the transaction location differs from the customer-reported "
                "location and the device is unrecognized, the case must be routed to "
                "full analyst review at high priority."},
    {"doc_id": "POL-FRD-02", "version": "2.1", "section": "1.3",
     "chunk_id": "POL-FRD-02:v2.1:s1.3:c1",
     "passage": "Duplicate payments: two posted charges with identical amount, merchant "
                "and channel within 24 hours are treated as probable duplicates and "
                "routed for merchant verification before any credit."},
    {"doc_id": "POL-FRD-02", "version": "2.1", "section": "1.5",
     "chunk_id": "POL-FRD-02:v2.1:s1.5:c1",
     "passage": "If both charges carry confirmed device and authentication evidence, "
                "the dispute requires customer confirmation of the second charge before "
                "resolution."},
    {"doc_id": "POL-FRD-03", "version": "1.4", "section": "3.2",
     "chunk_id": "POL-FRD-03:v1.4:s3.2:c1",
     "passage": "Device signals: an unrecognized device combined with unconfirmed "
                "authentication evidence raises the risk tier by one level. Recognized "
                "device plus confirmed authentication lowers it."},
    {"doc_id": "POL-FRD-03", "version": "1.4", "section": "3.6",
     "chunk_id": "POL-FRD-03:v1.4:s3.6:c1",
     "passage": "Missing or unavailable evidence must be recorded as a gap; the "
                "investigation continues but the report must list every missing item."},
    {"doc_id": "POL-RVW-01", "version": "4.0", "section": "5.1",
     "chunk_id": "POL-RVW-01:v4.0:s5.1:c1",
     "passage": "Human review is mandatory. No automated refund, account freeze or "
                "final fraud determination may be issued by the system. All routing "
                "decisions require a named analyst disposition with rationale."},
    {"doc_id": "POL-RVW-01", "version": "4.0", "section": "5.4",
     "chunk_id": "POL-RVW-01:v4.0:s5.4:c1",
     "passage": "Every investigation step, evidence fetch and disposition must be "
                "written to the append-only audit log with actor and timestamp."},
]
