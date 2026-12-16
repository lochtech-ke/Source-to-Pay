from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class MandateLimitsIn(BaseModel):
    currency: str = Field(default="KES", min_length=3, max_length=3)
    max_per_transaction: Decimal = Field(gt=Decimal("0"))
    daily_limit: Decimal = Field(gt=Decimal("0"))
    monthly_limit: Decimal = Field(gt=Decimal("0"))
    aggregate_exposure_limit: Decimal = Field(gt=Decimal("0"))
    step_up_threshold: Decimal = Field(gt=Decimal("0"))
    max_tx_per_day: int = Field(default=20, ge=1, le=500)


class MandateCreate(BaseModel):
    agent_id: uuid.UUID
    mandate_reference: str | None = None
    permitted_categories: list[str] = Field(min_length=1)
    permitted_tx_types: list[str] = Field(default_factory=lambda: ["invoice_payment"])
    permitted_suppliers: list[uuid.UUID] = Field(default_factory=list)
    permitted_currencies: list[str] = Field(default_factory=lambda: ["KES"])
    permitted_rails: list[str] = Field(default_factory=lambda: ["local_sandbox"])
    permitted_countries: list[str] = Field(default_factory=lambda: ["KE"])
    approval_rules: dict[str, Any] = Field(default_factory=dict)
    valid_days: int = Field(default=90, ge=1, le=3650)
    valid_from: dt.datetime | None = None
    valid_until: dt.datetime | None = None
    limits: MandateLimitsIn


class MandateLimitsOut(BaseModel):
    currency: str
    max_per_transaction: Decimal
    daily_limit: Decimal
    monthly_limit: Decimal
    aggregate_exposure_limit: Decimal
    step_up_threshold: Decimal
    max_tx_per_day: int

    model_config = {"from_attributes": True}


class MandateOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    mandate_reference: str
    version: int
    agent_id: uuid.UUID
    issued_by: uuid.UUID
    permitted_categories: list[str]
    permitted_tx_types: list[str]
    permitted_suppliers: list[str]
    permitted_currencies: list[str]
    permitted_rails: list[str]
    permitted_countries: list[str]
    approval_rules: dict[str, Any]
    valid_from: dt.datetime
    valid_until: dt.datetime
    status: str
    revocation_reason: str | None
    limits: MandateLimitsOut | None
    created_at: dt.datetime

    model_config = {"from_attributes": True}


class MandateRevokeRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=255)


class ConsentCreate(BaseModel):
    purpose: str = Field(pattern=r"^(delegate_payment_authority|initiate_payments|share_data_with_suppliers|recurring_payments)$")
    terms_version: str = Field(default="1.0")
    constraints: dict[str, Any] = Field(default_factory=dict)
    ttl_days: int = Field(default=365, ge=1, le=3650)


class ConsentOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    principal_user_id: uuid.UUID
    purpose: str
    terms_version: str
    constraints: dict[str, Any]
    evidence_hash: str
    granted_at: dt.datetime
    expires_at: dt.datetime
    revoked_at: dt.datetime | None

    model_config = {"from_attributes": True}


class PolicyCreate(BaseModel):
    policy_code: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=160)
    engine_type: str = Field(default="deterministic", pattern=r"^(deterministic|opa)$")
    rules: dict[str, Any] = Field(default_factory=dict)


class PolicyOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    policy_code: str
    name: str
    version: int
    engine_type: str
    rules: dict[str, Any]
    is_active: bool
    created_at: dt.datetime

    model_config = {"from_attributes": True}


class PolicyDecisionOut(BaseModel):
    id: uuid.UUID
    decision_reference: str
    policy_version: int
    agent_id: uuid.UUID | None
    mandate_id: uuid.UUID | None
    mandate_version: int | None
    transaction_reference: str | None
    subject_type: str
    subject_id: str
    outcome: str
    reason_codes: list[str]
    evidence_refs: list[str]
    decided_at: dt.datetime

    model_config = {"from_attributes": True}


class ApprovalDecisionRequest(BaseModel):
    approved: bool
    comment: str | None = Field(default=None, max_length=500)


class ApprovalOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    subject_type: str
    subject_id: uuid.UUID
    required_role: str
    requester_user_id: uuid.UUID
    approver_user_id: uuid.UUID | None
    decision: str
    comment: str | None
    decided_at: dt.datetime | None
    created_at: dt.datetime

    model_config = {"from_attributes": True}


class ActionAuthorizationRequest(BaseModel):
    mandate_id: uuid.UUID
    action_type: str = Field(default="invoice_payment", min_length=2, max_length=64)
    category: str = Field(min_length=2, max_length=80)
    amount: Decimal = Field(gt=Decimal("0"))
    currency: str = Field(default="KES", min_length=3, max_length=3)
    rail: str = Field(default="local_sandbox", min_length=2, max_length=40)
    country: str = Field(default="KE", min_length=2, max_length=2)
    supplier_id: uuid.UUID | None = None
    resource_id: str = Field(default="action-request", min_length=1, max_length=128)


class ActionAuthorizationOut(BaseModel):
    decision_reference: str
    agent_id: uuid.UUID
    mandate_id: uuid.UUID
    mandate_version: int | None
    policy_version: int
    outcome: str
    reason_codes: list[str]
    audit_event_seq: int
    audit_event_hash: str
    decided_at: dt.datetime
