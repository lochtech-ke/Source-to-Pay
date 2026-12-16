# Procura — API, Agent Capabilities & Payment Adapter Specification

## 1. Versioned REST API Endpoints (`/api/v1`)
All endpoints return structured error envelopes:
```json
{"error": {"code": "ERROR_CODE", "message": "Human readable explanation", "detail": null}}
```

- **Auth (`/api/v1/auth`):** `POST /login`, `POST /agent-token`, `GET /me`
- **Organisations & Users (`/api/v1/organisations`, `/departments`, `/users`):** Tenant bootstrap, current org, department budgets/cost centers, RBAC user provisioning
- **Agents (`/api/v1/agents`):** Register agent, list/get, rotate key (`POST /{id}/rotate-key`), suspend/revoke (`POST /{id}/status`), activity log (`GET /{id}/activity`)
- **Mandates & Consents (`/api/v1/mandates`, `/consents`):** Issue/versioned mandates, revoke immediately (`POST /{id}/revoke`), grant/revoke purpose-bound consent
- **Policies (`/api/v1/policies`):** Publish versioned policy, list policies, evaluate fail-closed (`POST /evaluate`), audit policy decisions (`GET /decisions`)
- **Approvals (`/api/v1/approvals`):** List approvals, decide with Segregation of Duties (`POST /{id}/decide`)
- **Procurement (`/api/v1/suppliers`, `/procurement/requisitions`, `/procurement/rfqs`, `/purchase-orders`, `/goods-receipts`):** Onboard suppliers, add & human-verify encrypted beneficiaries, create NL/structured requisitions, issue RFQs, submit & TCO-score quotations, issue POs (approval-gated), record GRNs
- **Invoices (`/api/v1/invoices`):** Capture & 3-way match, duplicate detection, human exception approval
- **Transactions, Payments, Reconciliation & Disputes (`/api/v1/transactions`, `/payments`, `/reconciliation`, `/disputes`, `/analytics/overview`):** 15-state transaction lifecycle, idempotent execution, timeout inquiry recovery, timeline, reconciliation journal entries, disputes, live computed overview KPIs
- **Risk & Audit (`/api/v1/risk/assessments`, `/audit`, `/audit/verify`):** Risk assessments, tamper-evident audit stream & SHA-256 + HMAC seal verification

---

## 2. Agent Capability Definitions
1. **ProcurementAgent (`PROC-*`):** `requisitions:read`, `requisitions:write`, `suppliers:read`. Interprets NL requests into `StructuredRequisitionDraft` and classifies UNSPSC-aligned category.
2. **SourcingAgent (`SRC-*`):** `rfqs:read`, `rfqs:write`, `suppliers:read`. Issues RFQs to KYB-verified/sanctions-clear suppliers and computes deterministic TCO scores.
3. **InvoiceAgent (`INV-*`):** `invoices:read`, `invoices:write`, `purchase_orders:read`. Runs `DocumentExtractor`, sanitizes prompt injection patterns, and triggers 3-way match.
4. **PaymentReconciliationAgent (`PAY-*`):** `transactions:read`, `transactions:write`, `reconciliation:write`. Prepares payment instructions, requests independent Trust/Policy authorisation, submits via `PaymentAdapter`, and triggers reconciliation.

**Hard Restrictions (all agents):** Cannot issue/modify mandates, cannot approve approvals/exceptions, cannot add/modify supplier beneficiaries, cannot mutate audit logs, cannot bypass fail-closed PolicyEngine.

---

## 3. Payment Adapter Specification
- **Interface (`backend/payments/adapter.py`):** `initiate_payment`, `inquire_status`, `cancel_payment`, `refund_or_reverse`, `fetch_reconciliation_records`.
- **Implemented MVP Adapter:** `LocalSandboxPaymentAdapter` (`is_sandbox=True`) supporting deterministic `settled`, `failed`, and `timeout` (`uncertain`) simulation with idempotency-key deduplication.
- **Prepared Stub:** `MpesaDarajaStubAdapter` (fails explicitly with `PROVIDER_NOT_CONFIGURED` until Daraja credentials and security certificate are provisioned).
