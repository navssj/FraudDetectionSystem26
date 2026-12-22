"""API validation + surface tests."""
from tests.conftest import ANALYST, CUSTOMER, make_case


def test_validation_rejects_short_complaint(client):
    r = client.post("/api/cases", headers=CUSTOMER,
                    json={"customer_id": "CUST-1024", "transaction_id": "TXN-98765",
                          "complaint_text": "bad"})
    assert r.status_code == 422


def test_missing_case_404(client):
    assert client.get("/api/cases/BFS-FRD-9999", headers=ANALYST).status_code == 404
    assert client.get("/api/cases/BFS-FRD-9999/audit", headers=ANALYST).status_code == 404


def test_unknown_runtime_400(client):
    case = make_case(client)
    r = client.post(f"/api/cases/{case['case_id']}/investigate?runtime=nope",
                    headers=ANALYST)
    assert r.status_code == 400


def test_health_reports_llm_mode(client):
    r = client.get("/api/health").json()
    assert r["status"] == "ok"
    assert r["llm"]["enabled"] is False          # no key in test env
    assert set(r["runtimes"]) == {"langgraph", "adk"}


def test_audit_trail_is_append_only_ordered(client):
    case = make_case(client)
    cid = case["case_id"]
    client.post(f"/api/cases/{cid}/investigate?runtime=langgraph", headers=ANALYST)
    client.post(f"/api/cases/{cid}/review", headers=ANALYST,
                json={"analyst_id": "a1", "decision": "reject",
                      "rationale": "customer confirmed the charge"})
    trail = client.get(f"/api/cases/{cid}/audit", headers=ANALYST).json()
    assert [e["seq"] for e in trail] == sorted(e["seq"] for e in trail)
    assert trail[-1]["actor"] == "analyst:a1"
    assert client.get(f"/api/cases/{cid}", headers=ANALYST).json()["status"] == "rejected"
