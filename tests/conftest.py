"""Test fixtures — isolated in-memory-ish store + TestClient."""
import os
import sys
import tempfile
from pathlib import Path

# Point the DB at a temp file *before* app modules are imported
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["LLM_API_KEY"] = ""          # deterministic offline mode in tests
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient

from app import db
from app.config import settings
from app.main import app

# Keys come from the same settings the app uses — tests stay green no
# matter what credentials are configured in .env / environment.
ANALYST = {"X-API-Key": settings.ANALYST_API_KEY}
CUSTOMER = {"X-API-Key": settings.CUSTOMER_API_KEY}


@pytest.fixture()
def client():
    db.store.reset()
    return TestClient(app)


def make_case(client, **over):
    """Helper: submit a complaint, return the created case."""
    body = {
        "customer_id": "CUST-1024", "transaction_id": "TXN-98765",
        "complaint_text": "I did not make this ₹45,000 online card payment at "
                          "NovaMart. I was in Bengaluru; charge shows Mumbai.",
        "customer_location": "Bengaluru",
    } | over
    r = client.post("/api/cases", json=body, headers=CUSTOMER)
    assert r.status_code == 201, r.text
    return r.json()
