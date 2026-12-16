from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.base import (
    Base,
    JSONType,
    TenantScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    utcnow,
)


class Mandate(Base, UUIDPrimaryKeyMixin, TenantScopedMixin):
    __tablename__ = "mandates"
    __table_args__ = (
        UniqueConstraint("organisation_id", "mandate_reference", "version", name="uq_mandates_org_ref_ver"),
    )

    mandate_reference: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    parent_mandate_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("mandates.id", ondelete="SET NULL"), nullable=True
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("agents.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    issued_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    permitted_categories: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    permitted_tx_types: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    permitted_suppliers: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    permitted_currencies: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    permitted_rails: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    permitted_countries: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    approval_rules: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    valid_from: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_until: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")  # active | revoked | expired | superseded
    revoked_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    revocation_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    signature: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    limits: Mapped["MandateLimit | None"] = relationship(back_populates="mandate", uselist=False, cascade="all, delete-orphan")


class MandateLimit(Base, UUIDPrimaryKeyMixin, TenantScopedMixin):
    __tablename__ = "mandate_limits"

    mandate_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("mandates.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="KES")
    max_per_transaction: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    daily_limit: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    monthly_limit: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    aggregate_exposure_limit: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    step_up_threshold: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    max_tx_per_day: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    mandate: Mapped["Mandate"] = relationship(back_populates="limits")


class Consent(Base, UUIDPrimaryKeyMixin, TenantScopedMixin):
    __tablename__ = "consents"

    principal_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    purpose: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    terms_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    constraints: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    evidence_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    granted_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Policy(Base, UUIDPrimaryKeyMixin, TenantScopedMixin):
    __tablename__ = "policies"
    __table_args__ = (
        UniqueConstraint("organisation_id", "policy_code", "version", name="uq_policies_org_code_ver"),
    )

    policy_code: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    engine_type: Mapped[str] = mapped_column(String(32), nullable=False, default="deterministic")  # deterministic | opa
    rules: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class PolicyDecision(Base, UUIDPrimaryKeyMixin, TenantScopedMixin):
    __tablename__ = "policy_decisions"

    decision_reference: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    policy_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("policies.id", ondelete="SET NULL"), nullable=True
    )
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    agent_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    mandate_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    mandate_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    transaction_reference: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    subject_type: Mapped[str] = mapped_column(String(64), nullable=False)
    subject_id: Mapped[str] = mapped_column(String(128), nullable=False)
    outcome: Mapped[str] = mapped_column(String(48), nullable=False)
    reason_codes: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    evidence_refs: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    input_snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    decided_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class ExposureReservation(Base, UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin):
    __tablename__ = "exposure_reservations"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_exposure_reservations_positive_amount"),
    )

    mandate_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("mandates.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    requisition_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="reserved")  # reserved | committed | released | expired
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class Approval(Base, UUIDPrimaryKeyMixin, TenantScopedMixin):
    __tablename__ = "approvals"

    subject_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    subject_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    required_role: Mapped[str] = mapped_column(String(64), nullable=False)
    requester_user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    requested_by_actor: Mapped[str] = mapped_column(String(128), nullable=False)
    approver_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    decision: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")  # pending | approved | rejected
    challenge_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    comment: Mapped[str | None] = mapped_column(String(500), nullable=True)
    decided_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
