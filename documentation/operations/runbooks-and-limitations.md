# Procura — Installation, Operations Runbooks & Known Limitations Register

## 1. Local Installation & Verification Guide
1. Copy `.env.example` to `.env`.
2. Start PostgreSQL, Redis, and OPA (requires Docker Engine running):
   `docker compose up -d postgres redis opa`
3. Apply database migrations (includes PostgreSQL RLS policies):
   `alembic upgrade head`
4. Load clearly labelled Kenya demonstration data:
   `python scripts/seed_demo.py`
5. Run backend API:
   `uvicorn backend.main:app --reload --port 8000`
6. Run frontend console:
   `cd apps/web && npm run dev` (Windows PowerShell: `npm.cmd run dev`)
7. Run backend test suite:
   `pytest -v`

---

## 2. Operational Runbooks

### Runbook A: Suspected Agent Compromise / Key Rotation
1. Immediately suspend or revoke the agent via `POST /api/v1/agents/{id}/status` (or Agents console).
2. Rotate credentials (`POST /api/v1/agents/{id}/rotate-key`) — all existing short-lived JWTs signed with prior `key_id` fail immediately.
3. Revoke associated mandates (`POST /api/v1/mandates/{id}/revoke`) — blocked at both authorisation and pre-execution boundaries.
4. Inspect `GET /api/v1/audit` and verify chain integrity (`GET /api/v1/audit/verify`).

### Runbook B: Uncertain Payment Timeout Recovery
1. Transaction enters `UNDER_INVESTIGATION` and **retains** its `ExposureReservation`.
2. Do **not** issue a new transaction or blind retry (blocked with `409 TRANSACTION_UNDER_INVESTIGATION`).
3. Call `POST /api/v1/transactions/{id}/inquire` to query provider status using the original `idempotency_key` / `provider_reference`.
4. Once settled is confirmed, run `POST /api/v1/reconciliation/{id}` to record GL entries.

---

## 3. Known Limitations Register (MVP v1.0)

| ID | Limitation | Impact | Planned Remediation |
|---|---|---|---|
| KL-01 | **Payment Adapter is Local Simulator (`LocalSandboxPaymentAdapter`)** | No real KES/USD funds move; M-Pesa Daraja stub raises `PROVIDER_NOT_CONFIGURED`. | Supply Safaricom Daraja / PesaLink sandbox & production credentials and complete `MpesaDarajaStubAdapter`. |
| KL-02 | **Local Test Suite Executed Against SQLite While Docker Daemon Offline** | PostgreSQL-specific RLS policies and `SELECT FOR UPDATE` are written in migrations/services (`0001_initial_schema.py`), but runtime verification in this session used SQLite because Docker Engine was stopped. | Run `alembic upgrade head` and `pytest` against PostgreSQL 16 via `docker compose up -d postgres` / CI. |
| KL-03 | **KMS Signing Uses Local Ed25519 Keys (`LocalEd25519KMSSigner`)** | Signing keys are generated in-process rather than Cloud HSM/KMS. | Implement `CloudKMSSigner` (AWS KMS / GCP KMS / Vault Transit) behind `SignerProvider`. |
| KL-04 | **Document Extraction Uses `StructuredDocumentExtractor`** | PDF/image OCR is stubbed behind `DocumentExtractor` protocol. | Plug in AWS Textract / Azure Document Intelligence / multimodal LLM extractor with schema validation. |
| KL-05 | **Durable Workflow Engine Uses DB-Persisted State (`db_durable`)** | Temporal Server is not provisioned locally. | Enable `TemporalWorkflowBackend` when Temporal cluster is deployed. |
| KL-06 | **Frontend Build & E2E Playwright Browser Tests** | Backend API tests verify all 17 critical business/security invariants; Next.js build verification runs after `npm install` finishes. | Add Playwright E2E suite against running backend + frontend in CI. |
