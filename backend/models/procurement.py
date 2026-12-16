from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Date,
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


class Supplier(Base, UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin):
    __tablename__ = "suppliers"
    __table_args__ = (
        UniqueConstraint("organisation_id", "supplier_code", name="uq_suppliers_org_code"),
    )

    supplier_code: Mapped[str] = mapped_column(String(64), nullable=False)
    legal_name: Mapped[str] = mapped_column(String(200), nullable=False)
    registration_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tax_pin: Mapped[str | None] = mapped_column(String(64), nullable=True)  # e.g. Kenya KRA PIN
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, default="KE")
    categories: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    kyb_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")  # pending | verified | rejected | suspended
    sanctions_status: Mapped[str] = mapped_column(String(32), nullable=False, default="clear")  # clear | flagged
    risk_tier: Mapped[str] = mapped_column(String(32), nullable=False, default="low")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")

    beneficiaries: Mapped[list["SupplierBeneficiary"]] = relationship(
        back_populates="supplier", cascade="all, delete-orphan"
    )


class SupplierBeneficiary(Base, UUIDPrimaryKeyMixin, TenantScopedMixin):
    __tablename__ = "supplier_beneficiaries"
    __table_args__ = (
        UniqueConstraint("organisation_id", "supplier_id", "account_hash", name="uq_beneficiaries_org_sup_hash"),
    )

    supplier_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rail_type: Mapped[str] = mapped_column(String(40), nullable=False)  # local_sandbox | bank_transfer | mobile_money
    account_label: Mapped[str] = mapped_column(String(160), nullable=False)
    encrypted_account_details: Mapped[str] = mapped_column(String(2048), nullable=False)
    account_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="KES")
    bank_country: Mapped[str] = mapped_column(String(2), nullable=False, default="KE")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")  # pending | verified | rejected
    verified_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    verified_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    supplier: Mapped["Supplier"] = relationship(back_populates="beneficiaries")


class Requisition(Base, UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin):
    __tablename__ = "requisitions"
    __table_args__ = (
        UniqueConstraint("organisation_id", "reference", name="uq_requisitions_org_ref"),
    )

    reference: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    department_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    requester_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    initiated_by_agent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(String(2000), nullable=False)
    raw_prompt: Mapped[str | None] = mapped_column(String(4000), nullable=True)
    category_code: Mapped[str] = mapped_column(String(32), nullable=False)
    category_name: Mapped[str] = mapped_column(String(80), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False, default="units")
    estimated_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="KES")
    delivery_country: Mapped[str] = mapped_column(String(2), nullable=False, default="KE")
    needed_by_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="draft")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class RFQ(Base, UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin):
    __tablename__ = "rfqs"
    __table_args__ = (
        UniqueConstraint("organisation_id", "reference", name="uq_rfqs_org_ref"),
    )

    requisition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("requisitions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reference: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    invited_supplier_ids: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    due_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")  # open | closed | awarded
    created_by_agent_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)


class SupplierQuotation(Base, UUIDPrimaryKeyMixin, TenantScopedMixin):
    __tablename__ = "supplier_quotations"

    rfq_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("rfqs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False
    )
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    shipping_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    total_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="KES")
    lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False)
    payment_terms_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    tco_score: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    is_recommended: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    raw_document_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="submitted")  # submitted | selected | rejected
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class PurchaseOrder(Base, UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        UniqueConstraint("organisation_id", "po_number", name="uq_po_org_number"),
    )

    po_number: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    requisition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("requisitions.id", ondelete="RESTRICT"), nullable=False
    )
    quotation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("supplier_quotations.id", ondelete="SET NULL"), nullable=True
    )
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="KES")
    payment_terms_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    delivery_country: Mapped[str] = mapped_column(String(2), nullable=False, default="KE")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="issued")  # issued | partially_received | received | closed | cancelled
    approved_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    issued_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class GoodsReceipt(Base, UUIDPrimaryKeyMixin, TenantScopedMixin):
    __tablename__ = "goods_receipts"
    __table_args__ = (
        UniqueConstraint("organisation_id", "grn_number", name="uq_grn_org_number"),
    )

    grn_number: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("purchase_orders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    received_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    quantity_received: Mapped[int] = mapped_column(Integer, nullable=False)
    quality_accepted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    evidence_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    received_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
