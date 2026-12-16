from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class SupplierCreate(BaseModel):
    supplier_code: str = Field(min_length=2, max_length=64)
    legal_name: str = Field(min_length=2, max_length=200)
    registration_number: str | None = None
    tax_pin: str | None = None
    country_code: str = Field(default="KE", min_length=2, max_length=2)
    categories: list[str] = Field(default_factory=lambda: ["office_supplies"])
    kyb_status: str = Field(default="verified", pattern=r"^(pending|verified|rejected|suspended)$")
    sanctions_status: str = Field(default="clear", pattern=r"^(clear|flagged)$")


class SupplierBeneficiaryCreate(BaseModel):
    rail_type: str = Field(pattern=r"^(local_sandbox|bank_transfer|mobile_money|virtual_card|mpesa_daraja_stub)$")
    account_label: str = Field(min_length=2, max_length=160)
    account_number: str = Field(min_length=4, max_length=64)
    bank_or_paybill_code: str = Field(min_length=2, max_length=64)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    bank_country: str = Field(default="KE", min_length=2, max_length=2)


class SupplierBeneficiaryOut(BaseModel):
    id: uuid.UUID
    supplier_id: uuid.UUID
    rail_type: str
    account_label: str
    account_hash: str
    currency: str
    bank_country: str
    verification_status: str

    model_config = {"from_attributes": True}


class SupplierOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    supplier_code: str
    legal_name: str
    tax_pin: str | None
    country_code: str
    categories: list[str]
    kyb_status: str
    sanctions_status: str
    risk_tier: str
    status: str
    beneficiaries: list[SupplierBeneficiaryOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class RequisitionCreate(BaseModel):
    department_id: uuid.UUID
    requester_id: uuid.UUID | None = None
    title: str | None = None
    description: str | None = None
    raw_prompt: str | None = None
    category_name: str | None = None
    quantity: int | None = Field(default=None, ge=1)
    unit: str = "units"
    estimated_amount: Decimal | None = Field(default=None, gt=Decimal("0"))
    currency: str = Field(default="KES", min_length=3, max_length=3)
    delivery_country: str = Field(default="KE", min_length=2, max_length=2)
    needed_by_date: dt.date | None = None


class RequisitionOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    reference: str
    department_id: uuid.UUID
    requester_id: uuid.UUID
    initiated_by_agent_id: uuid.UUID | None
    title: str
    description: str
    category_code: str
    category_name: str
    quantity: int
    unit: str
    estimated_amount: Decimal
    currency: str
    delivery_country: str
    needed_by_date: dt.date
    status: str
    version: int
    created_at: dt.datetime

    model_config = {"from_attributes": True}


class RFQCreate(BaseModel):
    requisition_id: uuid.UUID
    supplier_ids: list[uuid.UUID] = Field(min_length=1)
    due_days: int = Field(default=5, ge=1, le=90)


class RFQOut(BaseModel):
    id: uuid.UUID
    requisition_id: uuid.UUID
    reference: str
    invited_supplier_ids: list[str]
    due_at: dt.datetime
    status: str

    model_config = {"from_attributes": True}


class QuotationCreate(BaseModel):
    supplier_id: uuid.UUID
    unit_price: Decimal = Field(gt=Decimal("0"))
    tax_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    shipping_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    currency: str = Field(default="KES", min_length=3, max_length=3)
    lead_time_days: int = Field(default=5, ge=1)
    payment_terms_days: int = Field(default=30, ge=0)
    raw_document_ref: str | None = None


class QuotationOut(BaseModel):
    id: uuid.UUID
    rfq_id: uuid.UUID
    supplier_id: uuid.UUID
    unit_price: Decimal
    tax_amount: Decimal
    shipping_amount: Decimal
    total_amount: Decimal
    currency: str
    lead_time_days: int
    payment_terms_days: int
    tco_score: Decimal | None
    is_recommended: bool
    status: str

    model_config = {"from_attributes": True}


class POCreate(BaseModel):
    requisition_id: uuid.UUID
    quotation_id: uuid.UUID


class PurchaseOrderOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    po_number: str
    requisition_id: uuid.UUID
    quotation_id: uuid.UUID | None
    supplier_id: uuid.UUID
    quantity: int
    unit_price: Decimal
    total_amount: Decimal
    currency: str
    payment_terms_days: int
    status: str
    issued_at: dt.datetime

    model_config = {"from_attributes": True}


class GoodsReceiptCreate(BaseModel):
    purchase_order_id: uuid.UUID
    quantity_received: int = Field(ge=1)
    quality_accepted: bool = True
    notes: str | None = None
    evidence_ref: str | None = None


class GoodsReceiptOut(BaseModel):
    id: uuid.UUID
    grn_number: str
    purchase_order_id: uuid.UUID
    received_by: uuid.UUID
    quantity_received: int
    quality_accepted: bool
    received_at: dt.datetime

    model_config = {"from_attributes": True}
