from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.auth import ActorContext, _load_user_permissions, get_current_actor
from backend.core.config import get_settings
from backend.core.errors import ProcuraError
from backend.core.security import (
    create_agent_access_token,
    create_user_access_token,
    verify_password,
)
from backend.database.session import get_db
from backend.models.identity import Organisation, User
from backend.schemas.identity import AgentTokenRequest, LoginRequest, TokenResponse
from backend.services.identity_service import IdentityService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login_user(body: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    org = db.scalar(select(Organisation).where(Organisation.slug == body.organisation_slug))
    if not org or org.status != "active":
        raise ProcuraError("AUTH_FAILED", "Invalid credentials", status_code=401)
    user = db.scalar(select(User).where(User.organisation_id == org.id, User.email == body.email.lower()))
    if not user or user.status != "active" or not verify_password(body.password, user.password_hash):
        raise ProcuraError("AUTH_FAILED", "Invalid credentials", status_code=401)

    roles, _ = _load_user_permissions(db, user.id, org.id)
    settings = get_settings()
    token = create_user_access_token(
        user_id=user.id,
        organisation_id=org.id,
        email=user.email,
        roles=roles,
        ttl_minutes=settings.jwt_access_ttl_minutes,
    )
    return TokenResponse(
        access_token=token,
        expires_in=settings.jwt_access_ttl_minutes * 60,
        actor_type="human",
        organisation_id=org.id,
    )


@router.post("/agent-token", response_model=TokenResponse)
def issue_agent_token(body: AgentTokenRequest, db: Session = Depends(get_db)) -> TokenResponse:
    agent, cred, scopes = IdentityService.authenticate_agent(
        db,
        organisation_slug=body.organisation_slug,
        agent_code=body.agent_code,
        secret=body.secret,
        attestation_hash=body.attestation_hash,
    )
    settings = get_settings()
    token = create_agent_access_token(
        agent_id=agent.id,
        organisation_id=agent.organisation_id,
        key_id=cred.key_id,
        attestation_hash=agent.attestation_hash,
        scopes=scopes,
        ttl_seconds=settings.agent_token_ttl_seconds,
    )
    return TokenResponse(
        access_token=token,
        expires_in=settings.agent_token_ttl_seconds,
        actor_type="agent",
        organisation_id=agent.organisation_id,
    )


@router.get("/me")
def whoami(actor: ActorContext = Depends(get_current_actor)) -> dict:
    return {
        "actor_type": actor.actor_type,
        "actor_id": str(actor.actor_id),
        "organisation_id": str(actor.organisation_id),
        "roles": actor.roles,
        "scopes": actor.scopes,
        "email": actor.email,
    }
