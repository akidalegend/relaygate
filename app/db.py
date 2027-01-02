import json
import threading
import uuid
from datetime import datetime, tzinfo, timezone
from typing import Any, Optional
import duckdb

class RelayDB:
    def __init__(self, db_path: str = "relaygate.duckdb"):
        self.db_path = db_path
        self._lock = threading.Lock()
        self._conn = duckdb.connect(self.db_path)
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS processed_events (
                    idempotency_key VARCHAR PRIMARY KEY,
                    event_id VARCHAR NOT NULL,
                    tenant_id VARCHAR NOT NULL,
                    claim_id VARCHAR NOT NULL,
                    claim_amount_gbp DOUBLE NOT NULL,
                    incident_type VARCHAR NOT NULL,
                    payload_json VARCHAR NOT NULL,
                    policy_action VARCHAR,
                    matched_rule VARCHAR,
                    received_at TIMESTAMP NOT NULL
                );
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS quarantine_events (
                    quarantine_id VARCHAR PRIMARY KEY,
                    idempotency_key VARCHAR,
                    raw_payload VARCHAR NOT NULL,
                    error_reason VARCHAR NOT NULL,
                    status VARCHAR NOT NULL,
                    received_at TIMESTAMP NOT NULL
                );
            """)

            cur.close()

    def quarantine_event(self, idempotency_key: Optional[str], raw_payload: Any, error_reason: str) -> str:
        quarantine_id = f"qtn_{uuid.uuid4().hex[:12]}"
        now =datetime.now(timezone.utc).replace(tzinfo=None)
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("""
                INSERT INTO quarantine_events (
                    quarantine_id, idempotency_key, raw_payload, error_reason, status, received_at
                ) VALUES (?, ?, ?, ?, 'PENDING_REPLAY', ?)
                """,
                [quarantine_id, idempotency_key, json.dumps(raw_payload, default=str), error_reason, now]
            )
            cur.close()
        return quarantine_id

    def get_processed_event(self, idempotency_key: str) -> Optional[dict[str, Any]]:
        with self._lock:
            cur = self._conn.cursor()
            row = cur.execute(
                "SELECT event_id, claim_id, received_at FROM processed_events WHERE idempotency_key = ?",
                [idempotency_key],
            ).fetchone()
            cur.close()
            if not row:
                return None
            return {
                "event_id": row[0],
                "claim_id": row[1],
                "received_at": row[2].isoformat() if hasattr(row[2], "isoformat") else str(row[2]),
            }

    def record_processed_event(
        self,
        idempotency_key: str,
        payload: dict[str, Any],
        policy_action: Optional[str] = None,
        matched_rule: Optional[str] = None,
    ) -> str:
        event_id = f"evt_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        with self._lock:
            cur = self._conn.cursor()
            cur.execute(
                """
                INSERT INTO processed_events (
                    idempotency_key, event_id, tenant_id, claim_id,
                    claim_amount_gbp, incident_type, policy_action,
                    matched_rule, payload_json, received_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    idempotency_key,
                    event_id,
                    payload["tenant_id"],
                    payload["claim_id"],
                    payload["claim_amount_gbp"],
                    payload["incident_type"],
                    policy_action,
                    matched_rule,
                    json.dumps(payload, default=str),
                    now,
                ],
            )
            cur.close()
        return event_id

    def close(self) -> None:
        with self._lock:
            self._conn.close()
       