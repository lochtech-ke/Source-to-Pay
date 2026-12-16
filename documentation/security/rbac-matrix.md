# Procura — Role and Permission Matrix (RBAC & Agent Scopes)

## Human Roles (Scoped to `organisation_id`)

| Resource / Action | `enterprise_admin` | `procurement_manager` | `finance_approver` | `requester` | `receiver` | `auditor` |
|---|---|---|---|---|---|---|
| `organisations`, `departments`, `users` | Read / Write | — | — | — | — | — |
| `agents` (register / rotate / status) | Read / Write | Read | — | — | — | — |
| `mandates`, `policies`, `consents` | Read / Write | — | Read | — | — | Read |
| `suppliers` & `beneficiaries` | Read / Write / Verify | Read / Write | — | — | — | — |
| `requisitions` | Read / Write / Approve | Read / Write / Approve | Read | Read / Write | — | — |
| `rfqs` & `quotations` | Read / Write | Read / Write | — | — | — | — |
| `purchase_orders` | Read / Write / Approve | Read / Write / Approve | Read / Approve | Read | Read | Read |
| `goods_receipts` | Read / Write | Read / Write | — | Read / Write | Read / Write | — |
| `invoices` & exceptions | Read / Write / Approve | — | Read / Approve | — | — | Read |
| `transactions` & `payments` | Read / Write / Approve | — | Read / Approve | — | — | Read |
| `reconciliation` | Read / Write | — | Read / Write | — | — | Read |
| `audit` | Read | Read | Read | — | — | Read |

## Segregation of Duties (SoD) & Agent Boundaries
- **Approvals (`ApprovalService.decide`)**: `approver_user_id != requester_user_id` enforced at service boundary.
- **Disputes (`PaymentService.resolve_dispute`)**: `arbiter_user_id != requester_id` enforced at service boundary.
- **Human-Only Actions (`require_human`)**: Registering/rotating/suspending agents, issuing/revoking mandates, granting/revoking consents, adding/verifying supplier beneficiaries, recording goods receipts, approving requisitions/transactions/invoice exceptions, and resolving disputes.
