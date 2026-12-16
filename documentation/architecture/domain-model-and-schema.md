# Procura — Domain Model & Database Schema (MVP v1.0)

## 1. Design Standards
- **Primary keys:** `UUID` (v4 / v7) on all 29 tables.
- **Monetary precision:** `NUMERIC(18, 2)` for monetary amounts and `CHAR(3)` ISO-4217 currency codes. No `FLOAT` / `DOUBLE` anywhere in financial models.
- **Tenant isolation:** `organisation_id UUID NOT NULL` on all tenant-scoped tables, indexed as leading/composite keys, reinforced by PostgreSQL RLS policies.
- **Auditability & immutability:** `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`, `updated_at TIMESTAMPTZ NOT NULL DEFAULT now()`, plus optimistic concurrency `version INTEGER NOT NULL DEFAULT 1` on mutable financial/authority entities. Historical mandates, policy versions, transactions, and audit events are never overwritten in place.

---

## 2. Entity Relationship Diagram

```mermaid
erDiagram
    organisations ||--o{ departments : has
    organisations ||--o{ users : employs
    organisations ||--o{ roles : defines
    roles ||--o{ permissions : grants
    organisations ||--o{ agents : owns
    agents ||--o{ agent_credentials : authenticates_with
    agents ||--o{ agent_capabilities : holds
    organisations ||--o{ mandates : issues
    agents ||--o{ mandates : receives
    mandates ||--o{ mandate_limits : enforces
    organisations ||--o{ consents : records
    organisations ||--o{ policies : configures
    policies ||--o{ policy_decisions : produces

    organisations ||--o{ suppliers : onboards
    suppliers ||--o{ supplier_beneficiaries : pays_to
    departments ||--o{ requisitions : requests
    requisitions ||--o{ rfqs : solicits
    rfqs ||--o{ supplier_quotations : receives
    requisitions ||--o{ purchase_orders : converts_to
    suppliers ||--o{ purchase_orders : fulfills
    purchase_orders ||--o{ goods_receipts : confirms
    purchase_orders ||--o{ invoices : bills_against
    suppliers ||--o{ invoices : submits

    requisitions ||--o{ exposure_reservations : reserves
    invoices ||--o{ transactions : settles_via
    mandates ||--o{ transactions : authorises
    transactions ||--o{ payment_attempts : executes_via
    transactions ||--o{ reconciliation_records : reconciles
    transactions ||--o{ risk_assessments : scored_by
    organisations ||--o{ approvals : governs
    organisations ||--o{ audit_events : logs
    transactions ||--o{ disputes : escalates_to
```

---

## 3. All 29 PostgreSQL Tables

### Plane A — Enterprise & Identity
1. **`organisations`**: `id`, `name`, `slug` (unique), `registration_number`, `country_code` (`KE`), `base_currency` (`KES`/`USD`), `supported_currencies` (JSONB), `settings` (JSONB), `status`, `created_at`, `updated_at`.
2. **`departments`**: `id`, `organisation_id` (FK), `code`, `name`, `cost_center` (unique per org), `budget_allocated` (`NUMERIC(18,2)`), `budget_currency`, `version`, `created_at`, `updated_at`.
3. **`users`**: `id`, `organisation_id` (FK), `department_id` (FK nullable), `email` (unique per org), `full_name`, `password_hash` (Argon2id/bcrypt), `oidc_subject`, `status`, `created_at`, `updated_at`.
4. **`roles`**: `id`, `organisation_id` (FK), `name` (`enterprise_admin`, `procurement_manager`, `finance_approver`, `requester`, `receiver`, `auditor`), `description`, `is_system`, `created_at`. (Plus `user_roles` join table.)
5. **`permissions`**: `id`, `role_id` (FK), `organisation_id` (FK), `resource`, `action`, `conditions` (JSONB for ABAC).

### Plane B — Agent Identity & Authority
6. **`agents`**: `id`, `organisation_id` (FK), `agent_code` (unique per org), `name`, `classification` (`procurement` | `sourcing` | `invoice` | `payment_reconciliation`), `autonomy_level` (`L0`-`L3`), `status` (`active` | `suspended` | `revoked`), `attestation_hash`, `created_by`, `created_at`, `updated_at`.
7. **`agent_credentials`**: `id`, `organisation_id` (FK), `agent_id` (FK), `key_id`, `public_key_pem` / `secret_hash`, `status` (`active` | `rotated` | `revoked`), `expires_at`, `last_used_at`, `created_at`.
8. **`agent_capabilities`**: `id`, `organisation_id` (FK), `agent_id` (FK), `capability_name`, `allowed_tools` (JSONB), `constraints` (JSONB), `granted_at`, `granted_by`.
9. **`mandates`**: `id`, `organisation_id` (FK), `mandate_reference` (unique), `version` (`INTEGER`), `parent_mandate_id` (FK nullable), `agent_id` (FK), `issued_by` (FK users), `permitted_categories` (JSONB), `permitted_tx_types` (JSONB), `permitted_suppliers` (JSONB), `permitted_currencies` (JSONB), `permitted_rails` (JSONB), `permitted_countries` (JSONB), `approval_rules` (JSONB), `valid_from`, `valid_until`, `status` (`active` | `revoked` | `expired` | `superseded`), `revoked_at`, `revoked_by`, `revocation_reason`, `signature`, `created_at`.
10. **`mandate_limits`**: `id`, `organisation_id` (FK), `mandate_id` (FK), `currency`, `max_per_transaction` (`NUMERIC(18,2)`), `daily_limit` (`NUMERIC(18,2)`), `monthly_limit` (`NUMERIC(18,2)`), `aggregate_exposure_limit` (`NUMERIC(18,2)`), `step_up_threshold` (`NUMERIC(18,2)`), `max_tx_per_day` (`INTEGER`), `version`, `created_at`.
11. **`consents`**: `id`, `organisation_id` (FK), `principal_user_id` (FK), `purpose` (`delegate_payment_authority` | `initiate_payments` | `share_data_with_suppliers`), `terms_version`, `constraints` (JSONB), `evidence_hash`, `granted_at`, `expires_at`, `revoked_at`.
12. **`policies`**: `id`, `organisation_id` (FK), `policy_code`, `name`, `version` (`INTEGER`), `engine_type` (`opa` | `deterministic`), `rules` (JSONB / Rego ref), `is_active`, `created_by`, `created_at`.
13. **`policy_decisions`**: `id`, `organisation_id` (FK), `decision_reference` (unique), `policy_id` (FK), `policy_version` (`INTEGER`), `agent_id` (FK nullable), `mandate_id` (FK nullable), `mandate_version` (`INTEGER` nullable), `transaction_id` (FK nullable), `subject_type`, `subject_id`, `outcome` (`PERMIT` | `DENY` | `REQUIRE_HUMAN_APPROVAL` | `REQUIRE_ADDITIONAL_VERIFICATION` | `HOLD_FOR_INVESTIGATION`), `reason_codes` (JSONB), `evidence_refs` (JSONB), `input_snapshot_hash`, `decided_at`.

### Plane C — Procurement & Suppliers
14. **`suppliers`**: `id`, `organisation_id` (FK), `supplier_code`, `legal_name`, `registration_number`, `tax_pin` (e.g., KRA PIN), `country_code`, `categories` (JSONB), `kyb_status` (`pending` | `verified` | `rejected` | `suspended`), `sanctions_status` (`clear` | `flagged`), `risk_tier`, `status`, `created_at`, `updated_at`.
15. **`supplier_beneficiaries`**: `id`, `organisation_id` (FK), `supplier_id` (FK), `rail_type` (`bank_transfer` | `mobile_money` | `virtual_card` | `sandbox`), `account_label`, `encrypted_account_details` (AEAD encrypted), `account_hash` (unique verifiable fingerprint), `currency`, `bank_country`, `verification_status` (`pending` | `verified` | `rejected`), `verified_by`, `verified_at`, `created_at`.
16. **`requisitions`**: `id`, `organisation_id` (FK), `reference` (unique e.g. `REQ-2026-0001`), `department_id` (FK), `requester_id` (FK users), `initiated_by_agent_id` (FK agents nullable), `title`, `description`, `raw_prompt`, `category_code`, `category_name`, `quantity`, `unit`, `estimated_amount` (`NUMERIC(18,2)`), `currency`, `delivery_country`, `needed_by_date`, `status`, `version`, `created_at`, `updated_at`.
17. **`rfqs`**: `id`, `organisation_id` (FK), `requisition_id` (FK), `reference` (unique), `invited_supplier_ids` (JSONB), `due_at`, `status`, `created_by_agent_id` (FK nullable), `created_at`, `updated_at`.
18. **`supplier_quotations`**: `id`, `organisation_id` (FK), `rfq_id` (FK), `supplier_id` (FK), `unit_price` (`NUMERIC(18,2)`), `tax_amount` (`NUMERIC(18,2)`), `shipping_amount` (`NUMERIC(18,2)`), `total_amount` (`NUMERIC(18,2)`), `currency`, `lead_time_days`, `payment_terms_days`, `tco_score` (`NUMERIC(6,4)`), `is_recommended`, `raw_document_ref`, `status`, `created_at`.
19. **`purchase_orders`**: `id`, `organisation_id` (FK), `po_number` (unique), `requisition_id` (FK), `quotation_id` (FK nullable), `supplier_id` (FK), `total_amount` (`NUMERIC(18,2)`), `currency`, `payment_terms_days`, `delivery_country`, `status`, `approved_by` (FK nullable), `issued_at`, `version`, `created_at`, `updated_at`.
20. **`goods_receipts`**: `id`, `organisation_id` (FK), `grn_number` (unique), `purchase_order_id` (FK), `received_by` (FK users), `quantity_received`, `quality_accepted` (`BOOLEAN`), `notes`, `evidence_ref`, `received_at`, `created_at`.

### Plane D — Invoices, Transactions, Payments, Risk & Audit
21. **`invoices`**: `id`, `organisation_id` (FK), `invoice_number`, `supplier_id` (FK), `purchase_order_id` (FK nullable), `beneficiary_id` (FK supplier_beneficiaries), `subtotal_amount` (`NUMERIC(18,2)`), `tax_amount` (`NUMERIC(18,2)`), `total_amount` (`NUMERIC(18,2)`), `currency`, `extraction_provider`, `extracted_payload` (JSONB), `validated_by_human_or_rule` (`BOOLEAN`), `three_way_match_status` (`pending` | `matched` | `discrepancy` | `exception_approved`), `match_details` (JSONB), `status`, `created_at`, `updated_at`. *(Unique constraint on `(organisation_id, supplier_id, invoice_number)` for duplicate prevention.)*
22. **`exposure_reservations`**: `id`, `organisation_id` (FK), `mandate_id` (FK), `department_id` (FK), `requisition_id` (FK nullable), `transaction_id` (FK nullable), `amount` (`NUMERIC(18,2)`), `currency`, `status` (`reserved` | `committed` | `released` | `expired`), `expires_at`, `version`, `created_at`, `updated_at`.
23. **`transactions`**: `id`, `organisation_id` (FK), `transaction_reference` (unique immutable), `idempotency_key` (unique per org), `purchase_order_id` (FK), `invoice_id` (FK), `supplier_id` (FK), `beneficiary_id` (FK), `agent_id` (FK), `mandate_id` (FK), `mandate_version` (`INTEGER`), `policy_decision_id` (FK), `amount` (`NUMERIC(18,2)`), `currency`, `rail_type`, `state` (15-state enum), `signed_instruction` (JSONB), `signature`, `provider_reference`, `version`, `created_at`, `updated_at`.
24. **`payment_attempts`**: `id`, `organisation_id` (FK), `transaction_id` (FK), `attempt_number` (`INTEGER`), `adapter_name`, `is_sandbox` (`BOOLEAN NOT NULL`), `idempotency_key`, `request_payload_hash`, `provider_reference`, `status` (`submitted` | `processing` | `settled` | `failed` | `uncertain`), `error_code`, `error_message`, `submitted_at`, `completed_at`.
25. **`reconciliation_records`**: `id`, `organisation_id` (FK), `transaction_id` (FK), `invoice_id` (FK), `purchase_order_id` (FK), `provider_reference`, `expected_amount` (`NUMERIC(18,2)`), `settled_amount` (`NUMERIC(18,2)`), `variance_amount` (`NUMERIC(18,2)`), `currency`, `status` (`matched` | `variance` | `unmatched`), `journal_entries` (JSONB), `reconciled_at`, `reconciled_by`.
26. **`risk_assessments`**: `id`, `organisation_id` (FK), `subject_type`, `subject_id`, `transaction_id` (FK nullable), `score` (`INTEGER` 0-100), `outcome` (`allow` | `step_up` | `hold` | `deny`), `reasons` (JSONB), `evaluated_at`.
27. **`approvals`**: `id`, `organisation_id` (FK), `subject_type` (`requisition` | `purchase_order` | `transaction` | `invoice_exception`), `subject_id`, `required_role`, `requested_by_actor`, `approver_user_id` (FK nullable), `decision` (`pending` | `approved` | `rejected`), `challenge_digest`, `comment`, `decided_at`, `created_at`. *(DB check constraint: `approver_user_id <> requester_id` where applicable.)*
28. **`audit_events`**: `id`, `organisation_id` (FK), `seq_number` (`BIGINT`), `correlation_id`, `actor_type` (`user` | `agent` | `system`), `actor_id`, `event_type`, `resource_type`, `resource_id`, `policy_version`, `mandate_version`, `transaction_reference`, `payload` (JSONB), `prev_hash`, `event_hash`, `hmac_seal`, `created_at`.
29. **`disputes`**: `id`, `organisation_id` (FK), `dispute_reference` (unique), `transaction_id` (FK), `dispute_type`, `claimed_amount` (`NUMERIC(18,2)`), `currency`, `description`, `proposed_liability` (JSONB), `status` (`open` | `assessed` | `resolved`), `arbiter_user_id` (FK nullable), `resolution` (JSONB), `opened_at`, `resolved_at`.
