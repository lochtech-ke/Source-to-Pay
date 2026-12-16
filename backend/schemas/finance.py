from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class InvoiceCreate(BaseModel):
    supplier_id: uuid.UUID
    purchase_order_id: uuid.UUID
    beneficiary_id: uuid.UUID
    invoice_number: str = Field(min_length=2, max_length=80)
    quantity_invoiced: int = Field(ge=1)
    unit_price: Decimal = Field(gt=Decimal("0"))
    subtotal_amount: Decimal = Field(gt=Decimal("0"))
    tax_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    shipping_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    total_amount: Decimal = Field(gt=Decimal("0"))
    currency: str = Field(default="KES", min_length=3, max_length=3)
    raw_document: dict[str, Any] = Field(default_factory=dict)


class InvoiceExceptionApproveRequest(BaseModel):
    comment: str = Field(min_length=5, max_length=500)


class InvoiceOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    invoice_number: str
    supplier_id: uuid.UUID
    purchase_order_id: uuid.UUID | None
    beneficiary_id: uuid.UUID
    quantity_invoiced: int
    unit_price: Decimal
    subtotal_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    currency: str
    extraction_provider: str
    validated_by_human_or_rule: bool
    three_way_match_status: str
    match_details: dict[str, Any]
    status: str
    created_at: dt.datetime

    model_config = {"from_attributes": True}


class TransactionCreateRequest(BaseModel):
    invoice_id: uuid.UUID
    agent_id: uuid.UUID
    mandate_id: uuid.UUID
    rail_type: str = Field(default="local_sandbox")
    idempotency_key: str = Field(min_length=8, max_length=128)


class TransactionExecuteRequest(BaseModel):
    simulate_outcome: str = Field(default="settled", pattern=r"^(settled|failed|timeout)$")


class TransactionOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    transaction_reference: str
    idempotency_key: str
    purchase_order_id: uuid.UUID
    invoice_id: uuid.UUID
    supplier_id: uuid.UUID
    beneficiary_id: uuid.UUID
    agent_id: uuid.UUID
    mandate_id: uuid.UUID
    mandate_version: int
    policy_decision_id: uuid.UUID | None
    reservation_id: uuid.UUID | None
    amount: Decimal
    currency: str
    rail_type: str
    state: str
    provider_reference: str | None
    failure_reason: str | None
    version: int
    created_at: dt.datetime

    model_config = {"from_attributes": True}


class PaymentAttemptOut(BaseModel):
    id: uuid.UUID
    transaction_id: uuid.UUID
    attempt_number: int
    adapter_name: str
    is_sandbox: bool
    idempotency_key: str
    provider_reference: str | None
    status: str
    error_code: str | None
    error_message: str | None
    submitted_at: dt.datetime
    completed_at: dt.datetime | None

    model_config = {"from_attributes": True}


class ReconciliationOut(BaseModel):
    id: uuid.UUID
    transaction_id: uuid.UUID
    invoice_id: uuid.UUID
    purchase_order_id: uuid.UUID
    provider_reference: str
    expected_amount: Decimal
    settled_amount: Decimal
    variance_amount: Decimal
    currency: str
    status: str
    journal_entries: list[dict[str, Any]]
    reconciled_at: dt.datetime

    model_config = {"from_attributes": True}


class RiskAssessmentOut(BaseModel):
    id: uuid.UUID
    subject_type: str
    subject_id: str
    transaction_id: uuid.UUID | None
    score: int
    outcome: str
    reasons: list[str]
    evaluated_at: dt.datetime

    model_config = {"from_attributes": True}


class DisputeCreate(BaseModel):
    transaction_id: uuid.UUID
    dispute_type: str = Field(pattern=r"^(unauthorised|goods_not_received|not_as_described|wrong_amount|duplicate_payment|payee_fraud)$")
    claimed_amount: Decimal = Field(gt=Decimal("0"))
    description: str = Field(min_length=5, max_length=1000)


class DisputeResolveRequest(BaseModel):
    accept_proposal: bool = True
    shares: dict[str, int] = Field(default_factory=lambda: {"supplier": 100})
    note: str = Field(min_length=3, max_length=500)


class DisputeOut(BaseModel):
    id: uuid.UUID
    dispute_reference: str
    transaction_id: uuid.UUID
    dispute_type: str
    claimed_amount: Decimal
    currency: str
    description: str
    proposed_liability: dict[str, Any]
    status: str
    resolution: dict[str, Any] | None = None
    opened_at: dt.datetime

    model_config = {"from_attributes": True}
