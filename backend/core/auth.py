from __future__ import annotations

import uuid
from dataclasses import dataclass

import jwt
from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.errors import ProcuraError
from backend.core.security import decode_access_token
from backend.database.session import get_db, set_tenant_rls_context
from backend.models.identity import Agent, AgentCredential, Permission, Role, User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class ActorContext:
    actor_type: str  # human | agent
    actor_id: uuid.UUID
    organisation_id: uuid.UUID
    roles: list[str]
    permissions: set[tuple[str, str]]  # (resource, action)
    scopes: list[str]
    email: str | None = None


def _load_user_permissions(db: Session, user_id: uuid.UUID, org_id: uuid.UUID) -> tuple[list[str], set[tuple[str, str]]]:
    rows = db.execute(
        select(Role.name, Permission.resource, Permission.action)
        .join(UserRole, UserRole.role_id == Role.id)
        .outerjoin(Permission, Permission.role_id == Role.id)
        .where(UserRole.user_id == user_id, Role.organisation_id == org_id)
    ).all()
    roles: set[str] = set()
    perms: set[tuple[str, str]] = set()
    for role_name, resource, action in rows:
        roles.add(role_name)
        if resource and action:
            perms.add((resource, action))
    return sorted(roles), perms


def get_current_actor(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    x_tenant_id: str | None = Header(default=None, alias="X-Tenant-ID"),
    db: Session = Depends(get_db),
) -> ActorContext:
    if not creds or not creds.credentials:
        raise ProcuraError("AUTH_REQUIRED", "Authentication token is required", status_code=401)
    try:
        claims = decode_access_token(creds.credentials)
    except jwt.ExpiredSignatureError:
        raise ProcuraError("TOKEN_EXPIRED", "Access token has expired", status_code=401)
    except jwt.InvalidTokenError:
        raise ProcuraError("AUTH_INVALID", "Invalid authentication token", status_code=401)

    actor_type = claims.get("actor_type")
    try:
        actor_id = uuid.UUID(claims["sub"])
        org_id = uuid.UUID(claims["org_id"])
    except Exception:
        raise ProcuraError("AUTH_INVALID", "Malformed token subject or tenant claim", status_code=401)

    if x_tenant_id:
        try:
            header_org = uuid.UUID(x_tenant_id)
        except ValueError:
            raise ProcuraError("INVALID_TENANT_HEADER", "Malformed X-Tenant-ID header", status_code=400)
        if header_org != org_id:
            raise ProcuraError("TENANT_ISOLATION_VIOLATION", "Cross-tenant access is denied", status_code=403)

    set_tenant_rls_context(db, str(org_id))

    if actor_type == "human":
        user = db.scalar(select(User).where(User.id == actor_id, User.organisation_id == org_id))
        if not user or user.status != "active":
            raise ProcuraError("USER_INACTIVE", "User is not active in this tenant", status_code=401)
        roles, perms = _load_user_permissions(db, user.id, org_id)
        return ActorContext(
            actor_type="human",
            actor_id=user.id,
            organisation_id=org_id,
            roles=roles,
            permissions=perms,
            scopes=[],
            email=user.email,
        )

    if actor_type == "agent":
        agent = db.scalar(select(Agent).where(Agent.id == actor_id, Agent.organisation_id == org_id))
        if not agent or agent.status != "active":
            raise ProcuraError("AGENT_INACTIVE", "Agent is suspended, revoked, or unknown", status_code=403)
        kid = claims.get("kid")
        cred = db.scalar(
            select(AgentCredential).where(
                AgentCredential.agent_id == agent.id,
                AgentCredential.key_id == kid,
                AgentCredential.status == "active",
            )
        )
        if not cred:
            raise ProcuraError("KEY_ROTATED_OR_REVOKED", "Agent credential is retired or revoked", status_code=401)
        if claims.get("att") != agent.attestation_hash:
            raise ProcuraError("ATTESTATION_MISMATCH", "Agent runtime attestation mismatch", status_code=403)
        return ActorContext(
            actor_type="agent",
            actor_id=agent.id,
            organisation_id=org_id,
            roles=[f"agent:{agent.classification}"],
            permissions=set(),
            scopes=list(claims.get("scopes", [])),
        )

    raise ProcuraError("AUTH_INVALID", "Unsupported actor type", status_code=401)


def require_human(actor: ActorContext = Depends(get_current_actor)) -> ActorContext:
    if actor.actor_type != "human":
        raise ProcuraError("HUMAN_REQUIRED", "Only an authorised human user may perform this action", status_code=403)
    return actor


def require_permission(resource: str, action: str):
    def _guard(actor: ActorContext = Depends(get_current_actor)) -> ActorContext:
        if actor.actor_type == "human":
            if "enterprise_admin" in actor.roles or (resource, action) in actor.permissions or ("*", "*") in actor.permissions:
                return actor
            raise ProcuraError(
                "FORBIDDEN",
                f"Missing permission '{resource}:{action}'",
                status_code=403,
            )
        # Agents must hold explicit scope "<resource>:<action>"
        scope = f"{resource}:{action}"
        if scope in actor.scopes:
            return actor
        raise ProcuraError("AGENT_SCOPE_DENIED", f"Agent lacks capability scope '{scope}'", status_code=403)

    return _guard


def enforce_tenant(actor: ActorContext, target_org_id: uuid.UUID) -> None:
    if actor.organisation_id != target_org_id:
        raise ProcuraError("TENANT_ISOLATION_VIOLATION", "Cross-tenant resource access denied", status_code=403)
