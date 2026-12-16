# Procura — MVP v1.0 Implementation Backlog & Execution Plan

> **Engineering Milestone Principle:** The first engineering milestone is **enterprise identity, agent registration, delegated mandates, and the policy enforcement mechanism**. Those foundations determine whether everything built afterwards can be trusted.
>
> **First Genuine Milestone Gate:** An agent can authenticate, request an action, be independently authorised or rejected, and leave a verifiable audit trail.

## Sprint 0: Foundation
- [x] Initialise repo structure (`apps/web`, `backend`, `contracts`, `infrastructure`, `documentation`, `scripts`, `Makefile`, `docker-compose.yml`, `.env.example`).
- [x] Configure Python environment (`pyproject.toml`), FastAPI app skeleton, Pydantic settings, structured logging, health checks.
- [x] Configure SQLAlchemy 2.0 + Alembic migrations + PostgreSQL schema & RLS setup (`backend/database/migrations/versions/0001_initial_schema.py`).
- [x] Initialise Next.js + React + TypeScript + Tailwind enterprise shell with collapsible 14-section sidebar.
- [x] Set up CI workflow (`.github/workflows/ci.yml`), pytest, and frontend build/smoke checks.
- **Sprint 0 Gate:** Health endpoints up, initial Alembic migration clean, frontend shell builds, CI config validated.

## Milestone 1 (Sprints 1–2): Enterprise Identity, Agents, Delegated Mandates & Policy Enforcement
- [x] Implement `organisations`, `departments`, `users`, `roles`, `permissions` models & `/api/v1/auth`, `/organisations`, `/departments`, `/users` endpoints.
- [x] Implement password hashing, OIDC/JWT-compatible auth, RBAC/ABAC dependency guards, and strict tenant scoping.
- [x] Implement `agents`, `agent_credentials`, `agent_capabilities` + `/api/v1/agents` + short-lived signed agent tokens, attestation verification, key rotation, suspend/revoke.
- [x] Implement `mandates`, `mandate_limits`, `consents` + `/api/v1/mandates`, `/api/v1/consents` with versioning, cryptographic signing, and instant revocation.
- [x] Implement `policies`, `policy_decisions` + independent fail-closed `PolicyEngine` + `POST /api/v1/policies/authorize-action`.
- [x] Implement `audit_events` append-only SHA-256 hash-chained + HMAC-sealed audit service + `/api/v1/audit/verify`.
- [x] Implement `exposure_reservations` with atomic DB-level locking and `approvals` workflow with Segregation of Duties.
- **Milestone 1 Gate:** An authenticated agent requests an action (`POST /api/v1/policies/authorize-action`), is independently authorised (`PERMIT`) or rejected (`DENY`) against its delegated mandate and policy rules, and leaves a verifiable hash-chained + HMAC-sealed audit trail.

## Sprint 3: Procurement
- [x] Implement `suppliers`, `supplier_beneficiaries` (encrypted details + verified `account_hash`) + `/api/v1/suppliers`.
- [x] Implement `requisitions`, `rfqs`, `supplier_quotations`, `purchase_orders`, `goods_receipts` + REST endpoints.
- [x] Implement `LLMGateway` (provider-independent) + `ProcurementAgent` (NL intake including Kenyan `Ksh` & classification) & `SourcingAgent` (RFQ + TCO comparison).
- [x] Build Procurement, Suppliers, and Purchase Orders UI workspaces.

## Sprint 4: Invoices & Finance
- [x] Implement `DocumentExtractor` abstraction + `InvoiceAgent` + prompt-injection detection.
- [x] Implement `invoices` + duplicate detection (`(org_id, supplier_id, invoice_number)`), beneficiary hash validation, exact arithmetic & 3-way match, and exception workflow.
- [x] Implement `risk_assessments` (deterministic scorer) + `/api/v1/risk`.
- [x] Build Invoices & Risk/Compliance UI pages.

## Sprint 5: Payment & Reconciliation
- [x] Implement 15-state `Transaction` state machine (`backend/payments/state_machine.py`) and 20-step deterministic execution boundary.
- [x] Implement KMS/signing abstraction (`SignerProvider`), `PaymentAdapter` interface, `LocalSandboxPaymentAdapter` (`is_sandbox=True`), and `MpesaDarajaStubAdapter`.
- [x] Implement `PaymentReconciliationAgent`, `payment_attempts`, idempotent submission, timeout inquiry recovery, and `reconciliation_records`.
- [x] Implement durable `WorkflowEngine` persistence & recovery (`db_durable`).
- [x] Build Overview Dashboard (live computed metrics), Payments Console (timeline + sandbox controls), Reconciliation, Analytics, Audit, and Administration views.

## Sprint 6: Integration, Localization & Hardening
- [x] Create clearly labelled Kenya demonstration seed data script (`scripts/seed_demo.py`).
- [x] Fetch and run automated tests against localized Kenyan datasets from Hugging Face, Kaggle, and GitHub (`test_kenya_localized_datasets.py`).
- [x] Run automated backend, security, concurrency, contract, and frontend build/smoke tests.
