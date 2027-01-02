# RelayGate

A multi-tenant webhook ingestion and deterministic policy-routing gateway built for messy enterprise deployments.

Legacy ERPs and CRMs retry webhooks on timeouts, drift schemas without warning, and mix dirty formatting into live payloads. **RelayGate** enforces zero-silent-failure ingestion, idempotency, dead-letter quarantine, and config-driven tenant routing before any downstream workflow or LLM layer is invoked.

## Architecture

```text
Legacy Webhook (JSON + Idempotency-Key)
        │
        ▼
┌───────────────────────────────┐
│ 1. Idempotency Gate (DuckDB)  │── Duplicate key ──► 200 OK (duplicate_ignored)
└───────────────────────────────┘
        │ New delivery
        ▼
┌───────────────────────────────┐
│ 2. Pydantic v2 Schema Contract│── ValidationError ─► Quarantine Table (DLQ)
│    (strict fields + cleanup)  │                      202 Accepted (PENDING_REPLAY)
└───────────────────────────────┘
        │ Validated payload
        ▼
┌───────────────────────────────┐
│ 3. YAML Policy Gate           │── Reads tenants/<tenant_id>.yaml
│    (deterministic routing)    │── Unknown tenant ──► HOLD_FOR_OPS_CONFIG
└───────────────────────────────┘
        │ Routed decision
        ▼
┌───────────────────────────────┐
│ 4. Persist & Audit (DuckDB)   │──► 201 Created (event_id, action, queue, SLA)
└───────────────────────────────┘