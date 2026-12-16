# Procura — Test Documentation & Mandatory Scenario Matrix

## Automated Test Suites
- **Backend (`pytest -v`):**
  - `backend/tests/test_health.py` — System & OpenAPI health.
  - `backend/tests/test_sprint1_identity_audit.py` — Multi-tenant isolation, RBAC, agent token issuance, key rotation invalidation, suspension, and SHA-256 + HMAC audit tamper detection.
  - `backend/tests/test_sprint2_authority_policy.py` — Mandate expiry/revocation, agent self-modification prevention, concurrent exposure reservations (`ThreadPoolExecutor`), SoD approval checks, and OPA outage fail-closed `DENY`.
  - `backend/tests/test_sprint3_procurement.py` — NL intake, blocked categories, agent beneficiary guard, RFQ/TCO scoring, approval-gated POs, GRN recording.
  - `backend/tests/test_sprint4_invoices_risk.py` — Unverified beneficiary rejection, 3-way match discrepancy & human-only exception approval, duplicate invoice detection, prompt injection flagging.
  - `backend/tests/test_sprint5_payments_e2e.py` — Full E2E S2P -> Sandbox settlement -> Reconciliation, idempotency replay, payment timeout inquiry recovery without blind retry, execution-time mandate revocation, invalid state transition rejection.
  - `backend/tests/test_sprint6_hardening_contracts.py` — Unmatched invoice blocked before payment until exception approved, step-up approval gating, dispute SoD resolution, HTTP security headers, and OpenAPI contract coverage.
- **Frontend (`apps/web/tests/smoke.test.mjs` & `next build`):**
  - Verifies all 14 primary console routes, sandbox labelling, and strict TypeScript compilation.
