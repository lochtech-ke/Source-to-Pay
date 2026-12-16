"""Add client user profile fields to users table.

Revision ID: 0002_user_profile_fields
Revises: 0001_initial_schema
Create Date: 2026-12-16
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0002_user_profile_fields"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("job_title", sa.String(length=120), nullable=True))
    op.add_column("users", sa.Column("phone", sa.String(length=40), nullable=True))
    op.add_column(
        "users",
        sa.Column("preferred_currency", sa.String(length=3), nullable=False, server_default="KES"),
    )
    op.add_column(
        "users",
        sa.Column("preferred_language", sa.String(length=16), nullable=False, server_default="en"),
    )


def downgrade() -> None:
    op.drop_column("users", "preferred_language")
    op.drop_column("users", "preferred_currency")
    op.drop_column("users", "phone")
    op.drop_column("users", "job_title")
