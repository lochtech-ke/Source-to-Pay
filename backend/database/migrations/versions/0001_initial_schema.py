"""Initial Procura schema with 29 tables and PostgreSQL Row-Level Security.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-16
"""
from __future__ import annotations

from alembic import op
from sqlalchemy import text

import backend.models  # noqa: F401
from backend.database.base import Base

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

TENANT_TABLES = [
    "departments",
    "users",
    "roles",
    "user_roles",
    "permissions",
    "agents",
    "agent_credentials",
    "agent_capabilities",
    "mandates",
    "mandate_limits",
    "consents",
    "policies",
    "policy_decisions",
    "exposure_reservations",
    "approvals",
    "suppliers",
    "supplier_beneficiaries",
    "requisitions",
    "rfqs",
    "supplier_quotations",
    "purchase_orders",
    "goods_receipts",
    "invoices",
    "transactions",
    "payment_attempts",
    "reconciliation_records",
    "risk_assessments",
    "disputes",
    "audit_events",
    "workflow_instances",
    "workflow_step_logs",
]


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    if bind.dialect.name == "postgresql":
        for table in TENANT_TABLES:
            bind.execute(text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
            bind.execute(
                text(
                    f"CREATE POLICY tenant_isolation_{table} ON {table} "
                    f"USING (current_setting('app.current_org_id', true) IS NULL "
                    f"OR organisation_id = current_setting('app.current_org_id', true)::uuid)"
                )
            )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
