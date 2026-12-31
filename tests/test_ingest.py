import pytest
from fastapi.testclient import TestClient
from app.main import app, db
from app.db import RelayDB

@pytedst.fixture(autouse=True)
def isolated_test_db(monkeypatch):
    test_db = RelayDB(db_path=":memory:")
    monkeypatch.setattr("app.main.db", test_db)
    yield test_db
    test_db.close()

client = TestClient(app)

def test_happy_path_normalise_dirty_currency():
    payload = {
        "claim_id": "CLM-1001",
        "tenant_id": "acme_insure",
        "policy_number": "POL-9981",
        "claim_amount_gbp": "£1,250.50",
        "incident_type": "collision",
        "customer_notes": "Rear ended in a parking lot.",
        "submitted_at": "2026-12-30T12:34:56Z",
    }
    resp = client.post("/v1/webhooks/claims", json=payload, headers={"Idempotency-Key": "key-001"})
    assert resp.status_code == 201
    assert resp.json()["status"] == "processed"

def test_duplicate_webhook_is_idempotent():
    payload = {
        "claim_id": "CLM-1002",
        "tenant_id": "acme_insure",
        "policy_number": "POL-9982",
        "claim_amount_gbp": 500.00,
        "incident_type": "glass",
        "customer_notes": "Cracked Windscreen",
        "submitted_at": "2026-12-30T09:15:00Z",
    }

    first = client.post("/v1/webhooks/claims", json=payload, headers={"Idempotency-Key": "key-dup"})
    second = client.post("/v1/webhooks/claims", json=payload, headers={"Idempotency-Key": "key-dup"})

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["status"] == "duplicate_ignored"
    assert second.json()["event_id"] == first.json()["event_id"]

def test_malformed_payload_is_quarantined_not_droppeed():
    bad_payload = {
        "claim_id": "CLM-BAD",
        "tenant_id": "acme_insure",
        "policy_number": "POL-9983",
        "claim_amount_gbp": -99.0,
        "incident_type": "alien_invasion",
        "customer_notes": "Broken claim amount and invalid incident type.",
        "submitted_at": "2026-12-30T09:15:00Z",
    }

    resp = client.post("/v1/webhooks/claims", json=bad_payload, headers={"Idempotency-Key": "key-bad"})
    assert resp.status_code == 202
    assert resp.json()["status"] == "quarantined"
    assert resp.json()["quarantine_id"].startswith("qtn_")

    