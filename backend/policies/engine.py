from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import httpx
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.audit.service import AuditService
from backend.core.config import get_settings
from backend.core.security import sha256_hex, utcnow
from backend.models.authority import Policy, PolicyDecision


class PolicyEvaluationInput(BaseModel):
    organisation_id: uuid.UUID
    tenant_status: str
    agent_id: uuid.UUID | None = None
    agent_status: str = "active"
    credential_active: bool = True
    mandate_id: uuid.UUID | None = None
    mandate_version: int | None = None
    mandate_status: str = "active"
    mandate_in_window: bool = True
    mandate_scope_ok: bool = True
    within_spending_limits: bool = True
    category: str
    blocked_categories: list[str] = Field(default_factory=lambda: ["gift_cards", "cash_equivalents", "personal"])
    supplier_kyb_verified: bool = True
    supplier_sanctions_clear: bool = True
    beneficiary_verified: bool = True
    budget_sufficient: bool = True
    approval_satisfied: bool = True
    risk_outcome: str = "allow"  # allow | step_up | hold | deny
    rail_permitted: bool = True
    country_and_currency_ok: bool = True
    three_way_matched: bool = True
    amount: Decimal = Field(default=Decimal("0.00"))
    subject_type: str = "transaction"
    subject_id: str = "pending"
    transaction_reference: str | None = None
    evidence_refs: list[str] = Field(default_factory=list)


class PolicyEngine:
    """Independent Policy Decision Service. Always fails closed on errors or outages."""

    @staticmethod
    def _evaluate_deterministic(inp: PolicyEvaluationInput) -> tuple[str, list[str]]:
        reasons: list[str] = []

        if inp.tenant_status != "active":
            reasons.append("TENANT_INACTIVE")
        if inp.agent_id and inp.agent_status != "active":
            reasons.append("AGENT_INACTIVE")
        if not inp.credential_active:
            reasons.append("CREDENTIAL_INACTIVE")
        if inp.mandate_status != "active":
            reasons.append("MANDATE_INACTIVE_OR_REVOKED")
        if not inp.mandate_in_window:
            reasons.append("MANDATE_EXPIRED")
        if not inp.mandate_scope_ok:
            reasons.append("MANDATE_SCOPE_VIOLATION")
        if not inp.within_spending_limits:
            reasons.append("SPENDING_LIMIT_EXCEEDED")
        if inp.category in inp.blocked_categories:
            reasons.append("BLOCKED_CATEGORY")
        if not inp.supplier_kyb_verified:
            reasons.append("SUPPLIER_KYB_UNVERIFIED")
        if not inp.supplier_sanctions_clear:
            reasons.append("SUPPLIER_SANCTIONS_HIT")
        if not inp.beneficiary_verified:
            reasons.append("BENEFICIARY_UNVERIFIED")
        if not inp.budget_sufficient:
            reasons.append("INSUFFICIENT_BUDGET")
        if not inp.rail_permitted:
            reasons.append("RAIL_NOT_PERMITTED")
        if not inp.country_and_currency_ok:
            reasons.append("COUNTRY_OR_CURRENCY_RESTRICTED")
        if not inp.three_way_matched:
            reasons.append("THREE_WAY_MATCH_REQUIRED")

        if reasons:
            return "DENY", reasons

        if inp.risk_outcome == "deny":
            return "DENY", ["RISK_DENIED"]
        if inp.risk_outcome == "hold":
            return "HOLD_FOR_INVESTIGATION", ["RISK_HOLD_TRIGGERED"]
        if not inp.approval_satisfied:
            return "REQUIRE_HUMAN_APPROVAL", ["APPROVAL_REQUIRED"]
        if inp.risk_outcome == "step_up":
            return "REQUIRE_ADDITIONAL_VERIFICATION", ["STEP_UP_VERIFICATION_REQUIRED"]

        return "PERMIT", ["ALL_CHECKS_PASSED"]

    @staticmethod
    def _evaluate_opa(opa_url: str, inp: PolicyEvaluationInput) -> tuple[str, list[str]]:
        payload = {"input": inp.model_dump(mode="json")}
        resp = httpx.post(opa_url, json=payload, timeout=3.0)
        resp.raise_for_status()
        data = resp.json().get("result")
        if not isinstance(data, dict) or "outcome" not in data:
            raise ValueError("Invalid OPA response shape")
        return str(data["outcome"]), list(data.get("reason_codes", ["OPA_DECISION"]))

    @classmethod
    def evaluate(
        cls,
        db: Session,
        inp: PolicyEvaluationInput,
        *,
        opa_url_override: str | None = None,
        mode_override: str | None = None,
    ) -> PolicyDecision:
        settings = get_settings()
        mode = mode_override or settings.policy_engine_mode
        opa_url = opa_url_override if opa_url_override is not None else settings.opa_url

        active_policy = db.scalar(
            select(Policy)
            .where(Policy.organisation_id == inp.organisation_id, Policy.is_active.is_(True))
            .order_by(Policy.version.desc())
            .limit(1)
        )
        policy_version = active_policy.version if active_policy else 1
        policy_id = active_policy.id if active_policy else None

        try:
            if mode == "opa":
                if not opa_url:
                    raise RuntimeError("OPA_URL not configured")
                outcome, reason_codes = cls._evaluate_opa(opa_url, inp)
            else:
                outcome, reason_codes = cls._evaluate_deterministic(inp)
        except Exception as exc:
            # Fail closed on policy engine outage or unexpected evaluation error
            outcome = "DENY"
            reason_codes = ["POLICY_ENGINE_UNAVAILABLE", f"FAIL_CLOSED:{type(exc).__name__}"]

        decision = PolicyDecision(
            organisation_id=inp.organisation_id,
            decision_reference=f"POL-{uuid.uuid4().hex[:10].upper()}",
            policy_id=policy_id,
            policy_version=policy_version,
            agent_id=inp.agent_id,
            mandate_id=inp.mandate_id,
            mandate_version=inp.mandate_version,
            transaction_reference=inp.transaction_reference,
            subject_type=inp.subject_type,
            subject_id=inp.subject_id,
            outcome=outcome,
            reason_codes=reason_codes,
            evidence_refs=inp.evidence_refs,
            input_snapshot_hash=sha256_hex(inp.model_dump(mode="json")),
            decided_at=utcnow(),
        )
        db.add(decision)
        db.flush()

        AuditService.record(
            db,
            organisation_id=inp.organisation_id,
            actor_type="system",
            actor_id="policy-engine",
            event_type="policy_decision_recorded",
            resource_type=inp.subject_type,
            resource_id=inp.subject_id,
            policy_version=policy_version,
            mandate_version=inp.mandate_version,
            transaction_reference=inp.transaction_reference,
            payload={
                "decision_reference": decision.decision_reference,
                "outcome": outcome,
                "reason_codes": reason_codes,
            },
        )
        db.commit()
        db.refresh(decision)
        return decision
