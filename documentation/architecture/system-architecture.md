# Procura — System Architecture Document (MVP v1.0)

## 1. Environment & Existing Repository Baseline

Inspection of `c:\Source-to-Pay` on 2026-12-16 confirmed:
- **Repository state:** Empty workspace (`0` files). No pre-existing framework or codebase exists.
- **Available local tooling:**
  - Python `3.14.1` (installed packages include `fastapi`, `pydantic`, `sqlalchemy`, `alembic`, `pytest`, `httpx`, `psycopg2`, `redis`, `cryptography`, `pyjwt`, `uvicorn`).
  - Node.js `v24.16.0`, npm `11.13.0` (`npm.cmd` required on Windows PowerShell due to script execution policy).
  - Git `2.52.0.windows.1`.
  - Docker CLI `29.0.1` installed, **Docker Engine daemon currently not running** (`//./pipe/docker_engine` unavailable), and no local `psql` or `redis-server` binaries on PATH.
  - Missing Python packages to install during Sprint 0 if needed: `temporalio` (or durable DB-backed workflow engine), `pydantic-settings`, `python-multipart`, `passlib`/`argon2-cffi`, and LLM provider SDKs (`anthropic` / `openai` behind our gateway abstraction).

---

## 2. Architectural Style: Modular Monolith with Hard Boundaries

Procura is built trust-first: **Milestone 1** establishes enterprise identity, agent registration, delegated mandates, independent policy enforcement, and tamper-evident auditability before any downstream commercial or financial execution is trusted.

Procura uses a **modular monolith** in FastAPI (`backend/`) paired with a Next.js App Router frontend (`apps/web/`). Unnecessary microservices are avoided in MVP v1.0, while **module boundaries** are enforced at the Python package, service-interface, and database transaction levels:

```mermaid
flowchart TB
    subgraph EXP["1. Experience Plane (apps/web - Next.js / TS / Tailwind)"]
        UI["14 Enterprise Workspaces<br/>Dashboard, Procurement, Mandates, Payments, Audit"]
    end

    subgraph API["API Gateway & Auth Layer (backend/api - FastAPI /api/v1)"]
        AUTH["OIDC / JWT Auth + RBAC + Tenant Context + Rate Limit"]
    end

    subgraph AGENT["2. Agentic Commerce Plane (backend/agents)"]
        GW["Model-Independent LLM Gateway (Structured Outputs)"]
        A1["ProcurementAgent"]
        A2["SourcingAgent"]
        A3["InvoiceAgent"]
        A4["PaymentReconciliationAgent"]
    end

    subgraph TRUST["3. Trust & Transaction Control Plane (Independent Boundary)"]
        IDP["Identity & Credential Service"]
        MND["Mandate & Consent Service"]
        POL["Independent Policy Engine (OPA-compatible interface)"]
        LIM["Limit & Atomic Exposure Ledger"]
        RSK["Risk & Kill-Switch Service"]
        AUD["Hash-Chained + HMAC-Sealed Audit Service"]
        TXN["Deterministic Transaction & State Machine Engine"]
    end

    subgraph EXEC["4. Execution & Connectivity Plane (backend/integrations, payments, workflows)"]
        WF["Durable Workflow Engine (Persisted State + Recovery)"]
        OCR["Document Extraction Adapter (Swappable OCR/LLM)"]
        PAY["Payment Adapter Interface -> LocalSandboxPaymentAdapter"]
        ERP["ERP / Ledger Connector Interface"]
    end

    DB[("PostgreSQL (Authoritative DB + RLS)")]
    RED[("Redis (Cache / Idempotency Lock / Rate Limit)")]

    EXP --> API
    API --> AGENT
    API --> TRUST
    AGENT -->|"Tool Calls Only (No Direct Financial Writes)"| TRUST
    AGENT -->|"Read/Draft Only"| EXEC
    TXN --> IDP & MND & POL & LIM & RSK & AUD
    TXN --> PAY
    WF --> AGENT & TRUST & EXEC
    TRUST --> DB
    EXEC --> DB
    API --> RED
```

---

## 3. Strict Module Boundaries

| Module | Package | Owns | Forbidden Dependencies / Rules |
|---|---|---|---|
| **Identity** | `backend/core/identity` | Orgs, departments, users, roles, permissions, OIDC/JWT auth, agent registration, short-lived credentials, key rotation | Agents cannot register themselves or issue/elevate tokens |
| **Authority** | `backend/services/authority` | Mandates, version history, revocation, spending limits, consents, approvals, SoD enforcement | Agents have read-only view of own mandate; cannot mutate mandates, consents, or approvals |
| **Procurement** | `backend/services/procurement` | Categories, budgets, requisitions, suppliers, RFQs, quotations, POs, goods receipts | Cannot initiate payments directly; must pass through Transaction Engine |
| **Finance** | `backend/services/finance` | Invoices, extraction validation, 3-way match, duplicate checks, exposure reservations, reconciliation | Cannot mark transactions `SETTLED` without provider confirmation |
| **Payments** | `backend/payments` | Transaction state machine, cryptographic signing (`KMS` abstraction), payment adapter interface, attempts, timeout recovery | Must fail closed if Policy Engine, Mandate, or KMS signing fails |
| **Policies** | `backend/policies` | Independent Policy Engine (`OPA` HTTP adapter + deterministic local Rego-equivalent rule evaluator fallback) | Never callable to mutate state; pure evaluation + persisted `PolicyDecision` record |
| **Risk** | `backend/services/risk` | Deterministic risk scoring, velocity/split checks, kill-switches, dispute/exception tracking | LLM cannot override `HOLD_FOR_INVESTIGATION` or `DENY` |
| **Audit** | `backend/audit` | Append-only hash-chained + HMAC-sealed audit log, evidence packs | No update/delete operations exposed anywhere in application code |

---

## 4. Key Architectural Decisions

### 4.1 Durable Workflow Engine
- **Requirement:** No in-memory background tasks for financial workflows; use Temporal or an explicitly designed durable workflow abstraction with persisted state and recovery semantics.
- **Design:** Implement a `WorkflowEngine` interface in `backend/workflows/` backed by a PostgreSQL-persisted durable workflow state machine (`workflow_instances`, `workflow_steps`, `workflow_events`, lease/retry timestamps, idempotent step handlers) with an optional `TemporalWorkflowBackend` adapter (`temporalio` SDK) enabled via configuration when Temporal Server is running. This guarantees full transactional consistency, crash recovery, and deterministic replay even before Docker/Temporal Server is spun up locally.

### 4.2 Independent Policy Engine
- **Design:** Implement `PolicyEvaluator` interface in `backend/policies/` supporting:
  1. **OPA REST Mode:** Calls external Open Policy Agent (`POST /v1/data/procura/authz`) when `OPA_URL` is configured.
  2. **Embedded Deterministic Policy Mode:** Versioned, declarative rule engine executing the identical policy contract locally (so MVP runs with zero external dependency gaps while keeping the exact OPA input/decision JSON contract).
  - **Fail-closed guarantee:** Any timeout, unreachable OPA endpoint, or schema error produces an execution block (`DENY` / error), never an implicit `PERMIT`.

### 4.3 Model-Independent LLM Gateway
- **Design:** `backend/agents/gateway.py` defines `LLMGateway` with structured JSON-schema outputs and explicit tool allow-lists per agent role. Concrete providers (`AnthropicProvider`, `OpenAIProvider`, `DeterministicMockProvider` for offline/CI tests) are selectable via env config. Critical business rules, monetary math, and state transitions live exclusively in Python services and the Policy Engine—never in LLM prompts.

### 4.4 KMS / Signing Abstraction
- **Design:** `SignerProvider` interface (`sign_digest`, `verify_signature`, `rotate_key`) with `LocalEd25519KMSSigner` (for dev/test using `cryptography` asymmetric Ed25519 keys, keeping signing keys outside LLM context) and `CloudKMSSigner` stub ready for AWS KMS / GCP KMS / HashiCorp Vault Transit.

### 4.5 Multi-Tenant Isolation
- Every tenant-owned table includes `organisation_id UUID NOT NULL`.
- Application layer injects `TenantContext` via dependency injection (`get_current_tenant`).
- PostgreSQL Row-Level Security (`ENABLE ROW LEVEL SECURITY` + `CREATE POLICY tenant_isolation ... USING (organisation_id = current_setting('app.current_org_id', true)::uuid)`) provides defense-in-depth at the DB layer.
