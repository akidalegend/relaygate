from typing import Any
from fastapi import FastAPI, Header, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.db import RelayDB
from app.schemas import ClaimWebhookPayload

app = FastAPI(title="RelayGate FDE Ingestion Gateway", version="0.1.0")
db = RelayDB()

@app.post("/v1/webhooks/claims")
def ingest_claim_webhook(
    raw_payload: dict[str, Any],
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    if not idempotency_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing required Idempotency-Key header",
        )

    existing = db.get_processed_event(idempotency_key)
    if existing:
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "status": "duplicate_ignored",
                "event_id": existing["event_id"],
                "claim_id": existing["claim_id"],
            },
        )

    try:
        validated = ClaimWebhookPayload.model_validate(raw_payload)
    except ValidationError as exc:
        quarantine_id = db.quarantine_event(
            idempotency_key=idempotency_key,
            raw_payload=raw_payload,
            error_reason=exc.json(),
        )
        return JSONResponse(
            status_code=status.HTTP_202_ACCEPTED,
            content={
                "status": "quarantined",
                "quarantine_id": quarantine_id,
                "message": "Payload failed schema validation. The event has been quarantined to DLQ for further investigation.",
            },
        )

    event_id = db.record_processed_event(idempotency_key, validated.model_dump())
    return JSONResponse(
        status_code=status.HTTP_201_CREATED,
        content={
        "status": "processed",
        "event_id": event_id,
        "claim_id": validated.claim_id,
        },
    )
