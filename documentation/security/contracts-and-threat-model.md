# Procura — Trust Contracts, Security & Regulatory Assumptions (MVP v1.0)

## 1. Machine Identity Contract (`AgentIdentity`)
- **Credentials:** Each agent receives an asymmetric Ed25519 identity keypair or KMS-backed signing reference (`key_id`) plus short-lived JWT/OIDC-compatible access tokens (`ttl <= 300s`, `aud="procura-control-plane"`, `scopes`, `att` runtime attestation hash).
- **Zero-trust rule:** Signing private keys and payment provider credentials are never placed into LLM prompts, agent memory, or frontend bundles.
- **Lifecycle:** `active` -> `suspended` (reversible by admin or automatic circuit-breaker) -> `revoked` (terminal; invalidates all active tokens immediately).

## 2. Mandate Contract (`Mandate`)
```json
{
  "mandate_id": "uuid",
  "mandate_reference": "MND-2026-0001",
  "version": 1,
  "organisation_id": "uuid",
  "agent_id": "uuid",
  "permitted_categories": ["office_supplies", "it_equipment"],
  "permitted_tx_types": ["invoice_payment"],
  "limits": {
    "currency": "KES",
    "max_per_transaction": "500000.00",
    "daily_limit": "1000000.00",
    "monthly_limit": "5000000.00",
    "aggregate_exposure_limit": "10000000.00",
    "step_up_threshold": "250000.00",
    "max_tx_per_day": 20
  },
  "permitted_suppliers": ["uuid"],
  "permitted_currencies": ["KES", "USD"],
  "permitted_rails": ["sandbox_local", "bank_transfer", "mobile_money"],
  "permitted_countries": ["KE"],
  "required_human_approvals": ["procurement_manager", "finance_approver"],
  "valid_from": "2026-12-16T00:00:00Z",
  "valid_until": "2027-03-16T23:59:59Z",
  "status": "active",
  "signature": "ed25519_sig_over_canonical_body"
}
```
- **Invariants:** Agents cannot issue, edit, extend, or revoke mandates. Any change creates `version + 1` and marks prior version `superseded`. At execution time, the Transaction Engine verifies `status == active`, `valid_from <= now <= valid_until`, cryptographic signature, and exact version match.

## 3. Policy Contract (`PolicyEvaluationRequest` -> `PolicyDecision`)
- **Inputs:** `organisation_id`, `tenant_status`, `agent` (id, status, credential status, scopes), `mandate` (id, version, status, limits, scopes), `budget_status`, `procurement_obligation` (PO + GRN + 3-way match status), `supplier` (KYB, sanctions, beneficiary verification), `approval_status` (including SoD check), `risk_assessment` (score, kill-switch status), `transaction` (amount, currency, rail, country).
- **Outputs:** `PERMIT`, `DENY`, `REQUIRE_HUMAN_APPROVAL`, `REQUIRE_ADDITIONAL_VERIFICATION`, `HOLD_FOR_INVESTIGATION` + `decision_id`, `policy_version`, `reason_codes[]`, `evidence_refs[]`, `timestamp`.
- **Fail-closed:** Policy engine unavailability or malformed input defaults to `DENY` / execution halt.

## 4. Transaction State Machine Contract
Allowed transitions only:
- `CREATED` -> `VALIDATING` | `CANCELLED`
- `VALIDATING` -> `PENDING_APPROVAL` | `AUTHORISED` | `REJECTED` | `UNDER_INVESTIGATION`
- `PENDING_APPROVAL` -> `AUTHORISED` | `REJECTED` | `CANCELLED`
- `AUTHORISED` -> `RESERVED` | `FAILED` | `CANCELLED`
- `RESERVED` -> `READY_FOR_EXECUTION` | `CANCELLED` | `UNDER_INVESTIGATION`
- `READY_FOR_EXECUTION` -> `SUBMITTED` | `FAILED`
- `SUBMITTED` -> `PROCESSING` | `SETTLED` | `FAILED` | `UNDER_INVESTIGATION`
- `PROCESSING` -> `SETTLED` | `FAILED` | `UNDER_INVESTIGATION`
- `SETTLED` -> `REVERSED` | `REFUNDED` | `UNDER_INVESTIGATION`
- `UNDER_INVESTIGATION` -> `SETTLED` | `FAILED` | `REVERSED` | `CANCELLED`

Every transition writes an immutable `audit_events` entry and enforces optimistic locking (`version`).

## 5. Payment Adapter Contract (`PaymentAdapter`)
- `initiate_payment(signed_instruction) -> PaymentAttemptResult`
- `inquire_status(provider_reference, idempotency_key) -> ProviderStatusResult`
- `cancel_payment(provider_reference) -> CancelResult`
- `refund_or_reverse(provider_reference, amount, reason) -> ReversalResult`
- `fetch_reconciliation_records(from_ts, to_ts) -> list[ProviderReconRecord]`
- `map_error(raw_error) -> NormalizedPaymentError`
- MVP implementation: `LocalSandboxPaymentAdapter` (`is_sandbox=True` persisted on every attempt and displayed in UI badges).

---

## 6. Security & Regulatory Assumptions (Kenya Initial / Africa-Ready)

1. **Payment Licensing & Custody Boundary (CBK National Payment System Act):** Procura acts as an **enterprise orchestration & trust control plane**, not a licensed PSP or deposit-taking entity. Actual funds movement occurs exclusively through regulated banks/PSPs (e.g., PesaLink, RTGS, M-Pesa B2B) via pluggable adapters; MVP uses an explicit local simulator.
2. **Data Protection (Kenya Data Protection Act, 2019 & ODPC):** Sensitive beneficiary bank/mobile-money details and PII are encrypted at rest (AEAD), minimised when shared with external LLMs or suppliers (`ConsentLedger`), and strictly tenant-isolated. Cross-border LLM API calls must respect enterprise data-processing terms (redacting raw bank/PII fields).
3. **Tax & Invoicing (KRA PIN & eTIMS):** MVP captures supplier Tax PIN and VAT/tax lines as validated invoice fields; live KRA eTIMS / TIMS QR verification is modelled as an integration adapter stub to be connected once enterprise KRA sandbox/production access is provided.
4. **AML / Sanctions / KYB:** MVP enforces explicit supplier `kyb_status`, `sanctions_status`, and out-of-band verified `supplier_beneficiaries` flags before payment execution, behind a pluggable compliance screening interface.
5. **Cryptographic Key Custody:** Local Ed25519 / KMS abstraction stands in for hardware-backed HSM/KMS signing in local dev; production deployment requires AWS KMS / GCP KMS / Vault Transit and separate key custody for the HMAC audit seal key.
6. **Prompt Injection & Untrusted Data:** All supplier PDFs/quotes/emails pass through structured extraction + deterministic schema/tolerance validation and are never injected as trusted instructions.
