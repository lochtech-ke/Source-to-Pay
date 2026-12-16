# Procura — Enterprise Agentic Procurement & Financial Transaction Infrastructure

Procura (MVP v1.0) is a multi-tenant, API-first, modular-monolith platform that enables enterprises (initial deployment: Kenya, Africa-ready architecture) to delegate procurement operations to specialised AI agents while enforcing independent cryptographic identity, versioned/revocable mandates, fail-closed policy decisions, atomic exposure reservations, segregation of duties, and tamper-evident audit logging.

## Architectural Planes
1. **Experience Plane (`apps/web`)** — Next.js + React + TypeScript + Tailwind CSS financial operations console.
2. **Agentic Commerce Plane (`backend/agents`)** — Model-independent LLM gateway + `ProcurementAgent`, `SourcingAgent`, `InvoiceAgent`, and `PaymentReconciliationAgent`.
3. **Trust & Transaction Control Plane (`backend/core`, `backend/services/authority`, `backend/policies`, `backend/services/risk`, `backend/audit`, `backend/payments`)** — Independent identity, mandates, consent, OPA-compatible policy engine, atomic limits, 15-state transaction engine, and hash-chained + HMAC-sealed audit log.
4. **Execution & Connectivity Plane (`backend/workflows`, `backend/integrations`, `backend/payments`)** — Persisted durable workflow engine, pluggable document extractor, and payment adapter interface (`LocalSandboxPaymentAdapter`, explicitly labelled as a simulator).

## Engineering Milestone 1 (Trust Foundation)
Procura's first milestone establishes **enterprise identity, agent registration, delegated mandates, independent policy enforcement, and verifiable auditability**: an agent authenticates (`POST /api/v1/auth/agent-token`), requests an action (`POST /api/v1/policies/authorize-action`), is independently authorised or rejected by the Trust & Policy Control Plane, and leaves a tamper-evident audit trail (`GET /api/v1/audit/verify`).

## Quick Start (Local Development)
1. Copy `.env.example` to `.env`.
2. Start PostgreSQL, Redis, and OPA (when Docker Engine is available): `docker compose up -d postgres redis opa`.
3. Run migrations: `alembic upgrade head`.
4. Seed Kenya demo tenant: `python scripts/seed_demo.py`.
5. Start backend API: `uvicorn backend.main:app --reload`.
6. Start frontend: `cd apps/web && npm run dev`.
7. Run tests: `pytest -v`.

> **Important:** All seeded data and `LocalSandboxPaymentAdapter` transactions are clearly labelled as demonstration/sandbox data and never represent live financial execution.
