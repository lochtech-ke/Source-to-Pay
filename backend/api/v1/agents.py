from __future__ import annotations

import uuid
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.audit.service import AuditService
from backend.core.auth import ActorContext, enforce_tenant, require_human, require_permission
from backend.core.errors import ProcuraError
from backend.database.session import get_db
from backend.models.audit import AuditEvent
from backend.models.identity import Agent, AgentCapability
from backend.schemas.identity import (
    AgentCreate,
    AgentOut,
    AgentRegisterResponse,
    AgentStatusUpdate,
    AuditEventOut,
)
from backend.services.identity_service import IdentityService

router = APIRouter(prefix="/agents", tags=["agents"])


def _agent_out(db: Session, agent: Agent) -> AgentOut:
    caps = list(db.scalars(select(AgentCapability.capability_name).where(AgentCapability.agent_id == agent.id)))
    return AgentOut(
        id=agent.id,
        organisation_id=agent.organisation_id,
        agent_code=agent.agent_code,
        name=agent.name,
        classification=agent.classification,
        autonomy_level=agent.autonomy_level,
        status=agent.status,
        attestation_hash=agent.attestation_hash,
        capabilities=sorted(caps),
    )


@router.post("", response_model=AgentRegisterResponse, status_code=201)
def register_agent(
    body: AgentCreate,
    actor: ActorContext = Depends(require_human),
    _perm: ActorContext = Depends(require_permission("agents", "write")),
    db: Session = Depends(get_db),
) -> AgentRegisterResponse:
    agent, kid, raw_secret = IdentityService.register_agent(
        db,
        organisation_id=actor.organisation_id,
        actor_id=actor.actor_id,
        agent_code=body.agent_code,
        name=body.name,
        classification=body.classification,
        autonomy_level=body.autonomy_level,
        capabilities=body.capabilities,
    )
    return AgentRegisterResponse(
        id=agent.id,
        organisation_id=agent.organisation_id,
        agent_code=agent.agent_code,
        name=agent.name,
        classification=agent.classification,
        autonomy_level=agent.autonomy_level,
        status=agent.status,
        attestation_hash=agent.attestation_hash,
        key_id=kid,
        bootstrap_secret=raw_secret,
    )


@router.get("", response_model=list[AgentOut])
def list_agents(
    actor: ActorContext = Depends(require_permission("agents", "read")), db: Session = Depends(get_db)
) -> list[AgentOut]:
    agents = list(db.scalars(select(Agent).where(Agent.organisation_id == actor.organisation_id)))
    return [_agent_out(db, a) for a in agents]


@router.get("/{agent_id}", response_model=AgentOut)
def get_agent(
    agent_id: uuid.UUID,
    actor: ActorContext = Depends(require_permission("agents", "read")),
    db: Session = Depends(get_db),
) -> AgentOut:
    agent = db.scalar(select(Agent).where(Agent.id == agent_id))
    if not agent:
        raise ProcuraError("AGENT_NOT_FOUND", "Agent not found", status_code=404)
    enforce_tenant(actor, agent.organisation_id)
    return _agent_out(db, agent)


@router.post("/{agent_id}/rotate-key")
def rotate_agent_key(
    agent_id: uuid.UUID,
    actor: ActorContext = Depends(require_human),
    _perm: ActorContext = Depends(require_permission("agents", "write")),
    db: Session = Depends(get_db),
) -> dict:
    agent, kid, raw_secret = IdentityService.rotate_agent_credential(
        db, organisation_id=actor.organisation_id, actor_id=actor.actor_id, agent_id=agent_id
    )
    return {"agent_id": str(agent.id), "key_id": kid, "bootstrap_secret": raw_secret}


@router.post("/{agent_id}/status", response_model=AgentOut)
def update_agent_status(
    agent_id: uuid.UUID,
    body: AgentStatusUpdate,
    actor: ActorContext = Depends(require_human),
    _perm: ActorContext = Depends(require_permission("agents", "write")),
    db: Session = Depends(get_db),
) -> AgentOut:
    agent = db.scalar(select(Agent).where(Agent.id == agent_id, Agent.organisation_id == actor.organisation_id))
    if not agent:
        raise ProcuraError("AGENT_NOT_FOUND", "Agent not found", status_code=404)
    if agent.status == "revoked" and body.status == "active":
        raise ProcuraError("AGENT_REVOKED", "Revoked agents cannot be reactivated; register a new agent", status_code=409)
    prev = agent.status
    agent.status = body.status
    AuditService.record(
        db,
        organisation_id=actor.organisation_id,
        actor_type="human",
        actor_id=str(actor.actor_id),
        event_type=f"agent_{body.status}",
        resource_type="agent",
        resource_id=str(agent.id),
        payload={"previous_status": prev, "reason": body.reason},
    )
    db.commit()
    db.refresh(agent)
    return _agent_out(db, agent)


@router.get("/{agent_id}/activity", response_model=list[AuditEventOut])
def agent_activity(
    agent_id: uuid.UUID,
    actor: ActorContext = Depends(require_permission("agents", "read")),
    db: Session = Depends(get_db),
) -> list[AuditEvent]:
    agent = db.scalar(select(Agent).where(Agent.id == agent_id))
    if not agent:
        raise ProcuraError("AGENT_NOT_FOUND", "Agent not found", status_code=404)
    enforce_tenant(actor, agent.organisation_id)
    return list(
        db.scalars(
            select(AuditEvent)
            .where(
                AuditEvent.organisation_id == actor.organisation_id,
                (AuditEvent.actor_id == str(agent_id)) | (AuditEvent.resource_id == str(agent_id)),
            )
            .order_by(AuditEvent.seq_number.desc())
            .limit(100)
        )
    )
