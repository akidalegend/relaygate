import json
import threading
import uuid
from datetime import datetime, tzinfo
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
                    paload_json VARCHAR NOT NULL,
                    received_at TIMESTAMP NOT NULL
                );
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS quarantined_events (
                    quarantine_id VARCHAR PRIMARY KEY,
                    idempotency_key VARCHAR,
                    raw_payload VARCHAR NOT NULL,
                    error_reason VARCHAR NOT NULL,
                    received_at TIMESTAMP NOT NULL
                );
            """)
            cur.close()

    def quarantine_event(self, idempotency_key: Optional[str], raw_payload: Any, error_reason: str) -> str:
        quarantine_id = f"qtn_{uuid.uuid4().hex[:12]}"
        now =datetime.now(timezone.utc).replace(tzinfo-None)
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("""
                INSERT INTO quarantined_events (quarantine_id, idempotency_key, raw_payload, error_reason, received_at, status)
                VALUES (?, ?, ?, ?, ?, 'PENDING REPLAY');
                """,
                [quarantine_id, idempotency_key, json.dumps(raw_payload), error_reason, now]
            )
            cur.close()
        return quarantine_id

    def close(self) -> None:
        with self._lock:
            self._conn.close()
       