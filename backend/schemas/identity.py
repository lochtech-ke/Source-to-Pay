from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class OrganisationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    registration_number: str | None = None
    country_code: str = Field(default="KE", min_length=2, max_length=2)
    base_currency: str = Field(default="KES", min_length=3, max_length=3)
    supported_currencies: list[str] = Field(default_factory=lambda: ["KES", "USD"])
    admin_email: str
    admin_full_name: str
    admin_password: str = Field(min_length=8)


class OrganisationOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    country_code: str
    base_currency: str
    supported_currencies: list[str]
    status: str
    created_at: dt.datetime

    model_config = {"from_attributes": True}


class DepartmentCreate(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=2, max_length=160)
    cost_center: str = Field(min_length=2, max_length=64)
    budget_allocated: Decimal = Field(ge=Decimal("0"))
    budget_currency: str = Field(default="KES", min_length=3, max_length=3)


class DepartmentOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    code: str
    name: str
    cost_center: str
    budget_allocated: Decimal
    budget_currency: str
    version: int

    model_config = {"from_attributes": True}


class UserCreate(BaseModel):
    email: str
    full_name: str
    password: str = Field(min_length=8)
    department_id: uuid.UUID | None = None
    role_names: list[str] = Field(default_factory=lambda: ["requester"])


class UserOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    department_id: uuid.UUID | None
    email: str
    full_name: str
    job_title: str | None = None
    phone: str | None = None
    preferred_currency: str = "KES"
    preferred_language: str = "en"
    status: str
    roles: list[str] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class ClientProfileOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    organisation_name: str
    organisation_slug: str
    country_code: str
    base_currency: str
    department_id: uuid.UUID | None
    department_name: str | None = None
    cost_center: str | None = None
    department_budget_allocated: Decimal | None = None
    email: str
    full_name: str
    job_title: str | None = None
    phone: str | None = None
    preferred_currency: str
    preferred_language: str
    status: str
    roles: list[str]
    permissions: list[str]
    created_at: dt.datetime


class ClientProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    job_title: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    preferred_currency: str | None = Field(default=None, min_length=3, max_length=3)
    preferred_language: str | None = Field(default=None, min_length=2, max_length=16)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    organisation_slug: str
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    actor_type: str
    organisation_id: uuid.UUID


class AgentCreate(BaseModel):
    agent_code: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=160)
    classification: str = Field(pattern=r"^(procurement|sourcing|invoice|payment_reconciliation)$")
    autonomy_level: str = Field(default="L1", pattern=r"^L[0-3]$")
    capabilities: list[str] = Field(default_factory=list)


class AgentRegisterResponse(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    agent_code: str
    name: str
    classification: str
    autonomy_level: str
    status: str
    attestation_hash: str
    key_id: int
    bootstrap_secret: str  # Returned once on registration/rotation; never stored in plaintext


class AgentOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    agent_code: str
    name: str
    classification: str
    autonomy_level: str
    status: str
    attestation_hash: str
    capabilities: list[str] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class AgentTokenRequest(BaseModel):
    organisation_slug: str
    agent_code: str
    secret: str
    attestation_hash: str


class AgentStatusUpdate(BaseModel):
    status: str = Field(pattern=r"^(active|suspended|revoked)$")
    reason: str = Field(min_length=3, max_length=255)


class AuditEventOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    seq_number: int
    correlation_id: str
    actor_type: str
    actor_id: str
    event_type: str
    resource_type: str
    resource_id: str
    policy_version: int | None
    mandate_version: int | None
    transaction_reference: str | None
    payload: dict[str, Any]
    prev_hash: str
    event_hash: str
    created_at: dt.datetime

    model_config = {"from_attributes": True}
