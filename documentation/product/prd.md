# Procura — Product Requirements Document (MVP v1.0)

**Product:** Procura — Enterprise Agentic Procurement & Financial Transaction Infrastructure  
**Build:** MVP v1.0  
**Initial Market:** Kenya (Africa-ready multi-currency / multi-entity architecture)  
**Target Customer:** Large enterprises and multi-entity corporate organisations  
**Architecture Style:** Hybrid-ready, API-first, multi-tenant modular monolith  

---

## 1. Purpose & Problem Statement

Enterprises want to automate Source-to-Pay (S2P) operations using autonomous AI agents without relinquishing financial control. Existing procurement tools lack native, cryptographically verifiable agent authority, while raw LLM agents lack independent policy enforcement, segregation of duties, exposure controls, and deterministic financial state machines.

Procura solves this by separating **intelligence** (Agentic Commerce Plane) from **control** (Trust & Transaction Control Plane) and **execution** (Execution & Connectivity Plane), surfaced through an enterprise financial operations UI (Experience Plane).

---

## 2. Architectural Planes & Core Principles

1. **Experience Plane:** Enterprise financial operations web application (Next.js / React / TypeScript / Tailwind) with 14 primary workspaces, structured tables, dashboards computed from authoritative records, approval consoles, and audit timelines.
2. **Agentic Commerce Plane:** Four specialised agents (`ProcurementAgent`, `SourcingAgent`, `InvoiceAgent`, `PaymentReconciliationAgent`) operating via a model-independent LLM gateway with explicit tool schemas and structured output validation.
3. **Trust & Transaction Control Plane:** Independent authority boundary enforcing machine identity, versioned/revocable mandates, cumulative spending limits with atomic exposure reservation, consent ledgers, independent policy decisions (fail-closed), risk evaluation, step-up confirmation, and tamper-evident audit logging. **Agents never self-authorise, self-approve, or directly mutate financial tables.**
4. **Execution & Connectivity Plane:** Pluggable payment adapters (starting with a clearly labelled `LocalSandboxPaymentAdapter`), OCR/document extraction abstraction, and ERP/supplier connectors.

### Non-Negotiable Integrity Rules
- Simulated/sandbox payment adapters are explicitly labelled and **never** represented as live rails.
- Monetary values use `NUMERIC` / `Decimal` (no floating-point arithmetic).
- Every material state change and policy decision is linked to an immutable reference, actor, policy version, and mandate version.
- External content (supplier quotes, emails, uploaded invoices) is treated strictly as untrusted data.

---

## 3. MVP v1.0 Scope

### 3.1 Enterprise & Tenant Management
- Organisation registration and multi-tenant isolation (tenant-scoped queries + PostgreSQL RLS).
- Departments, users, roles, and RBAC/ABAC permissions.
- Enterprise configuration: base currency (e.g., `KES`, `USD`), supported currencies, countries (initial: `KE`), procurement category taxonomy, spending thresholds, and Delegation of Authority (DoA) rules.

### 3.2 Agent Management
- Agent registration tied to an organisation, classification (Procurement, Sourcing, Invoice, Payment & Reconciliation), capability allow-lists, runtime status (`active`, `suspended`, `revoked`), short-lived credentials + rotation, and activity history.

### 3.3 Delegated Authority & Mandates
- Enterprise administrators issue signed, versioned, expiring, revocable mandates specifying: agent ID, organisation ID, permitted categories, transaction types, per-transaction limit, daily/monthly/aggregate caps, permitted suppliers, currencies, payment rails, countries, required human approvals / step-up threshold, and validity window.
- Revocation or expiry takes effect immediately at the execution boundary. Agents cannot create or alter mandates.

### 3.4 Procurement Management (Intake -> PO -> Receipt)
- Natural-language and structured procurement intake -> requisition creation.
- Configurable category taxonomy (MVP seed: Office Supplies & IT Equipment; extensible UNSPSC-aligned taxonomy).
- Budget availability check, policy evaluation, supplier discovery, RFQ issuance, quotation capture, TCO comparison, explainable recommendation, human DoA approval (with Segregation of Duties), PO generation, and Goods Receipt recording.

### 3.5 Invoice Management & 3-Way Match
- Invoice upload & extraction behind a pluggable `DocumentExtractor` interface.
- Validation of extracted fields before financial use; supplier and beneficiary bank-hash verification; duplicate invoice detection; 3-way match (PO vs. Goods Receipt vs. Invoice) within configurable tolerance; exception handling.

### 3.6 Payment Orchestration & Reconciliation
- Deterministic 15-state transaction machine (`CREATED` -> ... -> `SETTLED` / `FAILED` / `REVERSED` / `UNDER_INVESTIGATION`).
- 20-step pre-execution verification pipeline, atomic exposure reservation, idempotency keys, signed payment instructions, clearly labelled local sandbox payment adapter, status polling / timeout recovery (never blind retry), settlement confirmation, reconciliation records, and full audit timeline.

### 3.7 Governance, Risk & Audit
- Independent policy engine (`PERMIT`, `DENY`, `REQUIRE_HUMAN_APPROVAL`, `REQUIRE_ADDITIONAL_VERIFICATION`, `HOLD_FOR_INVESTIGATION`).
- Risk scoring, kill-switch / freeze controls, segregation of duties, exception/dispute records, and hash-chained + HMAC-sealed audit log.

---

## 4. Engineering Milestones & Definition of Done

### Milestone 1 — Trust & Control Foundation (First Genuine Milestone)
The first engineering milestone establishes **enterprise identity, agent registration, delegated mandates, and the policy enforcement mechanism**. Those foundations determine whether everything built afterwards can be trusted.
- **Milestone 1 Exit Criterion:** An agent can authenticate with short-lived credentials and runtime attestation, request an action (`POST /api/v1/policies/authorize-action`), be independently authorised (`PERMIT`) or rejected (`DENY`) against its delegated mandate and independent fail-closed policy engine, and leave a cryptographically verifiable (SHA-256 hash-chained + HMAC-sealed) audit trail.

### Milestone 2 (MVP v1.0 Completion) — End-to-End S2P & Sandbox Settlement
The MVP is complete when one end-to-end Kenya enterprise procurement-to-payment flow executes reliably through API and UI:
1. Authorised employee submits a procurement request (natural language or form).
2. `ProcurementAgent` extracts structured requirements, classifies category, and creates a requisition.
3. Policy engine + budget check validate the request against enterprise rules and agent mandate.
4. `SourcingAgent` issues RFQs to approved suppliers, collects quotations, and produces an explainable TCO comparison.
5. Authorised human approver (distinct from requester) approves the requisition/purchase.
6. System issues a Purchase Order and records budget commitment.
7. Authorised receiving user records Goods Receipt.
8. `InvoiceAgent` extracts and validates a supplier invoice; system runs duplicate checks, beneficiary verification, and 3-way match.
9. Trust & Transaction Control Plane re-verifies agent identity, current mandate version/revocation, consent, policy, risk score, and reserves exposure atomically.
10. `PaymentReconciliationAgent` submits the signed instruction via the payment orchestration service to the `LocalSandboxPaymentAdapter`.
11. System queries provider status, confirms settlement, creates reconciliation records, releases unused commitment, and displays the complete tamper-evident audit timeline in the UI.
12. All 17 mandatory security, concurrency, failure-recovery, and authorisation tests pass.

---

## 5. Out of Scope for MVP v1.0 (Explicitly Deferred)
- Live banking / M-Pesa Daraja / PesaLink / SWIFT production credentials (interfaces prepared; sandbox adapter implemented).
- Live KRA eTIMS tax invoice API integration (adapter boundary defined; local validation in MVP).
- Full enterprise SSO/IdP federation beyond standard OIDC-compatible token verification and local RBAC auth.
- Multi-tier sub-delegation UI (domain model supports `parent_mandate_id`; admin UI focuses on primary mandates in MVP).
