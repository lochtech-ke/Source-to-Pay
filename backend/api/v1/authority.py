from __future__ import annotations

import uuid
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.audit.service import AuditService
from backend.core.auth import ActorContext, enforce_tenant, get_current_actor, require_human, require_permission
from backend.core.errors import ProcuraError
from backend.database.session import get_db
from backend.models.authority import Approval, Consent, Mandate, MandateLimit, Policy, PolicyDecision
from backend.models.identity import Agent, AgentCredential, Organisation
from backend.policies.engine import PolicyEngine, PolicyEvaluationInput
from backend.schemas.authority import (
    ActionAuthorizationOut,
    ActionAuthorizationRequest,
    ApprovalDecisionRequest,
    ApprovalOut,
    ConsentCreate,
    ConsentOut,
    MandateCreate,
    MandateOut,
    MandateRevokeRequest,
    PolicyCreate,
    PolicyDecisionOut,
    PolicyOut,
)
from backend.services.authority_service import ApprovalService, ConsentService, MandateService, _as_utc

mandates_router = APIRouter(prefix="/mandates", tags=["mandates"])
consents_router = APIRouter(prefix="/consents", tags=["consents"])
policies_router = APIRouter(prefix="/policies", tags=["policies"])
approvals_router = APIRouter(prefix="/approvals", tags=["approvals"])


@mandates_router.post("", response_model=MandateOut, status_code=201)
def issue_mandate(
    body: MandateCreate,
    actor: ActorContext = Depends(require_human),
    _perm: ActorContext = Depends(require_permission("mandates", "write")),
    db: Session = Depends(get_db),
) -> Mandate:
    return MandateService.issue_mandate(
        db,
        organisation_id=actor.organisation_id,
        issuer_user_id=actor.actor_id,
        data=body,
    )


@mandates_router.get("", response_model=list[MandateOut])
def list_mandates(
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> list[Mandate]:
    stmt = (
        select(Mandate)
        .options(selectinload(Mandate.limits))
        .where(Mandate.organisation_id == actor.organisation_id)
        .order_by(Mandate.created_at.desc())
    )
    if actor.actor_type == "agent":
        stmt = stmt.where(Mandate.agent_id == actor.actor_id)
    return list(db.scalars(stmt))


@mandates_router.post("/{mandate_id}/revoke", response_model=MandateOut)
def revoke_mandate(
    mandate_id: uuid.UUID,
    body: MandateRevokeRequest,
    actor: ActorContext = Depends(require_human),
    _perm: ActorContext = Depends(require_permission("mandates", "write")),
    db: Session = Depends(get_db),
) -> Mandate:
    return MandateService.revoke_mandate(
        db,
        organisation_id=actor.organisation_id,
        revoker_user_id=actor.actor_id,
        mandate_id=mandate_id,
        reason=body.reason,
    )


@consents_router.post("", response_model=ConsentOut, status_code=201)
def grant_consent(
    body: ConsentCreate,
    actor: ActorContext = Depends(require_human),
    db: Session = Depends(get_db),
) -> Consent:
    return ConsentService.grant(
        db,
        organisation_id=actor.organisation_id,
        principal_user_id=actor.actor_id,
        purpose=body.purpose,
        terms_version=body.terms_version,
        constraints=body.constraints,
        ttl_days=body.ttl_days,
    )


@consents_router.get("", response_model=list[ConsentOut])
def list_consents(
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> list[Consent]:
    return list(
        db.scalars(
            select(Consent)
            .where(Consent.organisation_id == actor.organisation_id)
            .order_by(Consent.granted_at.desc())
        )
    )


@consents_router.post("/{consent_id}/revoke", response_model=ConsentOut)
def revoke_consent(
    consent_id: uuid.UUID,
    actor: ActorContext = Depends(require_human),
    db: Session = Depends(get_db),
) -> Consent:
    return ConsentService.revoke(
        db, organisation_id=actor.organisation_id, actor_id=actor.actor_id, consent_id=consent_id
    )


@policies_router.post("", response_model=PolicyOut, status_code=201)
def create_policy(
    body: PolicyCreate,
    actor: ActorContext = Depends(require_human),
    _perm: ActorContext = Depends(require_permission("policies", "write")),
    db: Session = Depends(get_db),
) -> Policy:
    latest = db.scalar(
        select(Policy)
        .where(Policy.organisation_id == actor.organisation_id, Policy.policy_code == body.policy_code)
        .order_by(Policy.version.desc())
        .limit(1)
    )
    version = (latest.version + 1) if latest else 1
    if latest:
        latest.is_active = False

    policy = Policy(
        organisation_id=actor.organisation_id,
        policy_code=body.policy_code,
        name=body.name,
        version=version,
        engine_type=body.engine_type,
        rules=body.rules,
        is_active=True,
        created_by=actor.actor_id,
    )
    db.add(policy)
    db.flush()
    AuditService.record(
        db,
        organisation_id=actor.organisation_id,
        actor_type="human",
        actor_id=str(actor.actor_id),
        event_type="policy_published",
        resource_type="policy",
        resource_id=str(policy.id),
        policy_version=policy.version,
        payload={"policy_code": policy.policy_code, "engine_type": policy.engine_type},
    )
    db.commit()
    db.refresh(policy)
    return policy


@policies_router.get("", response_model=list[PolicyOut])
def list_policies(
    actor: ActorContext = Depends(require_permission("policies", "read")),
    db: Session = Depends(get_db),
) -> list[Policy]:
    return list(
        db.scalars(
            select(Policy)
            .where(Policy.organisation_id == actor.organisation_id)
            .order_by(Policy.created_at.desc())
        )
    )


@policies_router.post("/evaluate", response_model=PolicyDecisionOut)
def evaluate_policy(
    body: PolicyEvaluationInput,
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> PolicyDecision:
    enforce_tenant(actor, body.organisation_id)
    return PolicyEngine.evaluate(db, body)


@policies_router.post("/authorize-action", response_model=ActionAuthorizationOut)
def authorize_agent_action(
    body: ActionAuthorizationRequest,
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> ActionAuthorizationOut:
    """Milestone 1 Trust Gate: an authenticated agent requests an action and is
    independently authorised or rejected against its delegated mandate and policy rules,
    leaving a hash-chained and HMAC-sealed audit trail."""
    if actor.actor_type != "agent":
        raise ProcuraError("AGENT_REQUIRED", "Only an authenticated agent may request action authorisation", status_code=403)

    org = db.scalar(select(Organisation).where(Organisation.id == actor.organisation_id))
    agent = db.scalar(select(Agent).where(Agent.id == actor.actor_id, Agent.organisation_id == actor.organisation_id))
    cred = db.scalar(
        select(AgentCredential).where(AgentCredential.agent_id == actor.actor_id, AgentCredential.status == "active")
    )
    mandate = db.scalar(
        select(Mandate)
        .options(selectinload(Mandate.limits))
        .where(Mandate.id == body.mandate_id, Mandate.organisation_id == actor.organisation_id)
    )

    from backend.core.security import utcnow
    now = utcnow()
    mandate_status = "missing"
    mandate_in_window = False
    mandate_scope_ok = False
    within_limits = False
    rail_permitted = False
    country_currency_ok = False
    approval_satisfied = True
    mandate_version = None

    if mandate and mandate.agent_id == actor.actor_id:
        mandate_status = mandate.status
        mandate_version = mandate.version
        mandate_in_window = _as_utc(mandate.valid_from) <= now <= _as_utc(mandate.valid_until)
        supplier_ok = (not mandate.permitted_suppliers) or (
            body.supplier_id is not None and str(body.supplier_id) in mandate.permitted_suppliers
        )
        mandate_scope_ok = (
            body.category in mandate.permitted_categories
            and body.action_type in mandate.permitted_tx_types
            and supplier_ok
        )
        rail_permitted = body.rail in mandate.permitted_rails
        country_currency_ok = (
            body.currency.upper() in mandate.permitted_currencies
            and ((not mandate.permitted_countries) or body.country.upper() in mandate.permitted_countries)
        )
        lim = mandate.limits or db.scalar(select(MandateLimit).where(MandateLimit.mandate_id == mandate.id))
        if lim:
            within_limits = body.amount <= lim.max_per_transaction
            if body.amount > lim.step_up_threshold:
                approval_satisfied = False

    decision = PolicyEngine.evaluate(
        db,
        PolicyEvaluationInput(
            organisation_id=actor.organisation_id,
            tenant_status=org.status if org else "inactive",
            agent_id=actor.actor_id,
            agent_status=agent.status if agent else "inactive",
            credential_active=bool(cred),
            mandate_id=mandate.id if mandate else None,
            mandate_version=mandate_version,
            mandate_status=mandate_status,
            mandate_in_window=mandate_in_window,
            mandate_scope_ok=mandate_scope_ok,
            within_spending_limits=within_limits,
            category=body.category,
            approval_satisfied=approval_satisfied,
            rail_permitted=rail_permitted,
            country_and_currency_ok=country_currency_ok,
            three_way_matched=True,
            amount=body.amount,
            subject_type="agent_action",
            subject_id=body.resource_id,
            evidence_refs=[str(body.mandate_id)],
        ),
    )

    audit_ev = AuditService.record(
        db,
        organisation_id=actor.organisation_id,
        actor_type="agent",
        actor_id=str(actor.actor_id),
        event_type="agent_action_authorized" if decision.outcome == "PERMIT" else "agent_action_rejected",
        resource_type="agent_action",
        resource_id=body.resource_id,
        policy_version=decision.policy_version,
        mandate_version=mandate_version,
        payload={
            "decision_reference": decision.decision_reference,
            "action_type": body.action_type,
            "category": body.category,
            "amount": str(body.amount),
            "currency": body.currency.upper(),
            "outcome": decision.outcome,
            "reason_codes": decision.reason_codes,
        },
    )
    db.commit()

    return ActionAuthorizationOut(
        decision_reference=decision.decision_reference,
        agent_id=actor.actor_id,
        mandate_id=body.mandate_id,
        mandate_version=mandate_version,
        policy_version=decision.policy_version,
        outcome=decision.outcome,
        reason_codes=decision.reason_codes,
        audit_event_seq=audit_ev.seq_number,
        audit_event_hash=audit_ev.event_hash,
        decided_at=decision.decided_at,
    )


@policies_router.get("/decisions", response_model=list[PolicyDecisionOut])
def list_policy_decisions(
    actor: ActorContext = Depends(require_permission("policies", "read")),
    db: Session = Depends(get_db),
) -> list[PolicyDecision]:
    return list(
        db.scalars(
            select(PolicyDecision)
            .where(PolicyDecision.organisation_id == actor.organisation_id)
            .order_by(PolicyDecision.decided_at.desc())
            .limit(100)
        )
    )


@approvals_router.get("", response_model=list[ApprovalOut])
def list_approvals(
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> list[Approval]:
    return list(
        db.scalars(
            select(Approval)
            .where(Approval.organisation_id == actor.organisation_id)
            .order_by(Approval.created_at.desc())
        )
    )


@approvals_router.post("/{approval_id}/decide", response_model=ApprovalOut)
def decide_approval(
    approval_id: uuid.UUID,
    body: ApprovalDecisionRequest,
    actor: ActorContext = Depends(require_human),
    db: Session = Depends(get_db),
) -> Approval:
    return ApprovalService.decide(
        db,
        organisation_id=actor.organisation_id,
        approval_id=approval_id,
        approver_user_id=actor.actor_id,
        approver_roles=actor.roles,
        approved=body.approved,
        comment=body.comment,
    )
