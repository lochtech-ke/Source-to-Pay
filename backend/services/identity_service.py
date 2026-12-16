from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.audit.service import AuditService
from backend.core.errors import ProcuraError
from backend.core.security import (
    compute_attestation_hash,
    generate_raw_secret,
    get_signer,
    hash_agent_secret,
    hash_password,
    utcnow,
    verify_agent_secret,
    verify_password,
)
from backend.models.identity import (
    Agent,
    AgentCapability,
    AgentCredential,
    Department,
    Organisation,
    Permission,
    Role,
    User,
    UserRole,
)

DEFAULT_ROLE_PERMISSIONS: dict[str, list[tuple[str, str]]] = {
    "enterprise_admin": [("*", "*")],
    "procurement_manager": [
        ("requisitions", "read"),
        ("requisitions", "write"),
        ("requisitions", "approve"),
        ("rfqs", "read"),
        ("rfqs", "write"),
        ("suppliers", "read"),
        ("suppliers", "write"),
        ("purchase_orders", "read"),
        ("purchase_orders", "write"),
        ("purchase_orders", "approve"),
        ("goods_receipts", "read"),
        ("goods_receipts", "write"),
        ("agents", "read"),
        ("audit", "read"),
    ],
    "finance_approver": [
        ("requisitions", "read"),
        ("purchase_orders", "read"),
        ("purchase_orders", "approve"),
        ("invoices", "read"),
        ("invoices", "approve"),
        ("transactions", "read"),
        ("transactions", "approve"),
        ("payments", "read"),
        ("payments", "approve"),
        ("reconciliation", "read"),
        ("reconciliation", "write"),
        ("mandates", "read"),
        ("policies", "read"),
        ("risk", "read"),
        ("audit", "read"),
    ],
    "requester": [
        ("requisitions", "read"),
        ("requisitions", "write"),
        ("purchase_orders", "read"),
        ("goods_receipts", "read"),
        ("goods_receipts", "write"),
    ],
    "receiver": [
        ("purchase_orders", "read"),
        ("goods_receipts", "read"),
        ("goods_receipts", "write"),
    ],
    "auditor": [
        ("audit", "read"),
        ("transactions", "read"),
        ("mandates", "read"),
        ("policies", "read"),
        ("invoices", "read"),
        ("purchase_orders", "read"),
        ("reconciliation", "read"),
    ],
}


class IdentityService:
    @staticmethod
    def bootstrap_organisation(
        db: Session,
        *,
        name: str,
        slug: str,
        registration_number: str | None,
        country_code: str,
        base_currency: str,
        supported_currencies: list[str],
        admin_email: str,
        admin_full_name: str,
        admin_password: str,
    ) -> tuple[Organisation, User]:
        existing = db.scalar(select(Organisation).where(Organisation.slug == slug))
        if existing:
            raise ProcuraError("ORG_EXISTS", f"Organisation slug '{slug}' already exists", status_code=409)

        org = Organisation(
            name=name,
            slug=slug,
            registration_number=registration_number,
            country_code=country_code.upper(),
            base_currency=base_currency.upper(),
            supported_currencies=[c.upper() for c in supported_currencies],
            settings={"category_taxonomy": "UNSPSC_KE_V1", "demo": False},
        )
        db.add(org)
        db.flush()

        role_map: dict[str, Role] = {}
        for role_name, perms in DEFAULT_ROLE_PERMISSIONS.items():
            role = Role(
                organisation_id=org.id,
                name=role_name,
                description=f"Default {role_name} role",
                is_system=True,
            )
            db.add(role)
            db.flush()
            role_map[role_name] = role
            for res, act in perms:
                db.add(Permission(organisation_id=org.id, role_id=role.id, resource=res, action=act))

        admin = User(
            organisation_id=org.id,
            email=admin_email.lower(),
            full_name=admin_full_name,
            password_hash=hash_password(admin_password),
        )
        db.add(admin)
        db.flush()

        db.add(UserRole(organisation_id=org.id, user_id=admin.id, role_id=role_map["enterprise_admin"].id))
        AuditService.record(
            db,
            organisation_id=org.id,
            actor_type="human",
            actor_id=str(admin.id),
            event_type="organisation_registered",
            resource_type="organisation",
            resource_id=str(org.id),
            payload={"slug": org.slug, "country_code": org.country_code, "base_currency": org.base_currency},
        )
        db.commit()
        db.refresh(org)
        db.refresh(admin)
        return org, admin

    @staticmethod
    def create_user(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        actor_id: uuid.UUID,
        email: str,
        full_name: str,
        password: str,
        department_id: uuid.UUID | None,
        role_names: list[str],
    ) -> tuple[User, list[str]]:
        if db.scalar(select(User).where(User.organisation_id == organisation_id, User.email == email.lower())):
            raise ProcuraError("USER_EXISTS", "User email already exists in this organisation", status_code=409)
        if department_id:
            dept = db.scalar(
                select(Department).where(Department.id == department_id, Department.organisation_id == organisation_id)
            )
            if not dept:
                raise ProcuraError("DEPARTMENT_NOT_FOUND", "Department not found in tenant", status_code=404)

        roles = list(
            db.scalars(
                select(Role).where(Role.organisation_id == organisation_id, Role.name.in_(role_names))
            )
        )
        if len(roles) != len(set(role_names)):
            raise ProcuraError("ROLE_NOT_FOUND", "One or more roles do not exist in tenant", status_code=400)

        user = User(
            organisation_id=organisation_id,
            department_id=department_id,
            email=email.lower(),
            full_name=full_name,
            password_hash=hash_password(password),
        )
        db.add(user)
        db.flush()
        for r in roles:
            db.add(UserRole(organisation_id=organisation_id, user_id=user.id, role_id=r.id))
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="human",
            actor_id=str(actor_id),
            event_type="user_created",
            resource_type="user",
            resource_id=str(user.id),
            payload={"email": user.email, "roles": [r.name for r in roles]},
        )
        db.commit()
        db.refresh(user)
        return user, [r.name for r in roles]

    @staticmethod
    def register_agent(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        actor_id: uuid.UUID,
        agent_code: str,
        name: str,
        classification: str,
        autonomy_level: str,
        capabilities: list[str],
    ) -> tuple[Agent, int, str]:
        if db.scalar(select(Agent).where(Agent.organisation_id == organisation_id, Agent.agent_code == agent_code)):
            raise ProcuraError("AGENT_EXISTS", f"Agent code '{agent_code}' already exists", status_code=409)

        attestation = compute_attestation_hash(agent_code, classification)
        agent = Agent(
            organisation_id=organisation_id,
            agent_code=agent_code,
            name=name,
            classification=classification,
            autonomy_level=autonomy_level,
            status="active",
            attestation_hash=attestation,
            created_by=actor_id,
        )
        db.add(agent)
        db.flush()

        signer = get_signer()
        _priv_pem, pub_pem = signer.generate_keypair_pem()
        raw_secret = generate_raw_secret()
        cred = AgentCredential(
            organisation_id=organisation_id,
            agent_id=agent.id,
            key_id=1,
            public_key_pem=pub_pem,
            secret_hash=hash_agent_secret(raw_secret),
            status="active",
            expires_at=utcnow() + dt.timedelta(days=90),
        )
        db.add(cred)

        for cap in capabilities:
            db.add(
                AgentCapability(
                    organisation_id=organisation_id,
                    agent_id=agent.id,
                    capability_name=cap,
                    allowed_tools=[cap],
                    granted_by=actor_id,
                )
            )

        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="human",
            actor_id=str(actor_id),
            event_type="agent_registered",
            resource_type="agent",
            resource_id=str(agent.id),
            payload={
                "agent_code": agent_code,
                "classification": classification,
                "autonomy_level": autonomy_level,
                "capabilities": capabilities,
            },
        )
        db.commit()
        db.refresh(agent)
        return agent, 1, raw_secret

    @staticmethod
    def rotate_agent_credential(
        db: Session, *, organisation_id: uuid.UUID, actor_id: uuid.UUID, agent_id: uuid.UUID
    ) -> tuple[Agent, int, str]:
        agent = db.scalar(select(Agent).where(Agent.id == agent_id, Agent.organisation_id == organisation_id))
        if not agent:
            raise ProcuraError("AGENT_NOT_FOUND", "Agent not found", status_code=404)
        active_creds = list(
            db.scalars(
                select(AgentCredential).where(AgentCredential.agent_id == agent.id, AgentCredential.status == "active")
            )
        )
        max_kid = max((c.key_id for c in active_creds), default=0)
        for c in active_creds:
            c.status = "rotated"

        _priv_pem, pub_pem = get_signer().generate_keypair_pem()
        raw_secret = generate_raw_secret()
        new_kid = max_kid + 1
        db.add(
            AgentCredential(
                organisation_id=organisation_id,
                agent_id=agent.id,
                key_id=new_kid,
                public_key_pem=pub_pem,
                secret_hash=hash_agent_secret(raw_secret),
                status="active",
                expires_at=utcnow() + dt.timedelta(days=90),
            )
        )
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="human",
            actor_id=str(actor_id),
            event_type="agent_key_rotated",
            resource_type="agent",
            resource_id=str(agent.id),
            payload={"new_key_id": new_kid},
        )
        db.commit()
        return agent, new_kid, raw_secret

    @staticmethod
    def authenticate_agent(
        db: Session, *, organisation_slug: str, agent_code: str, secret: str, attestation_hash: str
    ) -> tuple[Agent, AgentCredential, list[str]]:
        org = db.scalar(select(Organisation).where(Organisation.slug == organisation_slug))
        if not org or org.status != "active":
            raise ProcuraError("AUTH_FAILED", "Invalid organisation or credentials", status_code=401)
        agent = db.scalar(select(Agent).where(Agent.organisation_id == org.id, Agent.agent_code == agent_code))
        if not agent:
            raise ProcuraError("AUTH_FAILED", "Invalid agent credentials", status_code=401)
        if agent.status != "active":
            raise ProcuraError("AGENT_INACTIVE", f"Agent is {agent.status}", status_code=403)
        if agent.attestation_hash != attestation_hash:
            raise ProcuraError("ATTESTATION_MISMATCH", "Agent runtime fingerprint not approved", status_code=403)
        cred = db.scalar(
            select(AgentCredential).where(AgentCredential.agent_id == agent.id, AgentCredential.status == "active")
        )
        if not cred or not verify_agent_secret(secret, cred.secret_hash):
            raise ProcuraError("AUTH_FAILED", "Invalid agent credentials", status_code=401)
        expires_at = cred.expires_at.replace(tzinfo=dt.timezone.utc) if cred.expires_at.tzinfo is None else cred.expires_at
        if expires_at < utcnow():
            raise ProcuraError("CREDENTIAL_EXPIRED", "Agent credential expired", status_code=401)
        cred.last_used_at = utcnow()
        caps = list(db.scalars(select(AgentCapability).where(AgentCapability.agent_id == agent.id)))
        scopes = sorted({t for c in caps for t in c.allowed_tools})
        db.commit()
        return agent, cred, scopes

    @staticmethod
    def get_client_profile(db: Session, *, user_id: uuid.UUID, organisation_id: uuid.UUID) -> dict:
        user = db.scalar(select(User).where(User.id == user_id, User.organisation_id == organisation_id))
        org = db.scalar(select(Organisation).where(Organisation.id == organisation_id))
        if not user or not org:
            raise ProcuraError("USER_NOT_FOUND", "Client user profile not found", status_code=404)
        dept = (
            db.scalar(
                select(Department).where(
                    Department.id == user.department_id, Department.organisation_id == organisation_id
                )
            )
            if user.department_id
            else None
        )
        rows = db.execute(
            select(Role.name, Permission.resource, Permission.action)
            .join(UserRole, UserRole.role_id == Role.id)
            .outerjoin(Permission, Permission.role_id == Role.id)
            .where(UserRole.user_id == user.id, Role.organisation_id == organisation_id)
        ).all()
        roles = sorted({r for r, _, _ in rows})
        perms = sorted({f"{res}:{act}" for _, res, act in rows if res and act})
        return {
            "id": user.id,
            "organisation_id": org.id,
            "organisation_name": org.name,
            "organisation_slug": org.slug,
            "country_code": org.country_code,
            "base_currency": org.base_currency,
            "department_id": dept.id if dept else None,
            "department_name": dept.name if dept else None,
            "cost_center": dept.cost_center if dept else None,
            "department_budget_allocated": dept.budget_allocated if dept else None,
            "email": user.email,
            "full_name": user.full_name,
            "job_title": user.job_title,
            "phone": user.phone,
            "preferred_currency": user.preferred_currency,
            "preferred_language": user.preferred_language,
            "status": user.status,
            "roles": roles,
            "permissions": perms,
            "created_at": user.created_at,
        }

    @staticmethod
    def update_client_profile(
        db: Session,
        *,
        user_id: uuid.UUID,
        organisation_id: uuid.UUID,
        full_name: str | None = None,
        job_title: str | None = None,
        phone: str | None = None,
        preferred_currency: str | None = None,
        preferred_language: str | None = None,
    ) -> dict:
        user = db.scalar(select(User).where(User.id == user_id, User.organisation_id == organisation_id))
        org = db.scalar(select(Organisation).where(Organisation.id == organisation_id))
        if not user or not org:
            raise ProcuraError("USER_NOT_FOUND", "Client user profile not found", status_code=404)

        changed: dict[str, str] = {}
        if full_name is not None:
            user.full_name = full_name.strip()
            changed["full_name"] = user.full_name
        if job_title is not None:
            user.job_title = job_title.strip() or None
            changed["job_title"] = user.job_title or ""
        if phone is not None:
            user.phone = phone.strip() or None
            changed["phone"] = user.phone or ""
        if preferred_currency is not None:
            cur = preferred_currency.upper()
            if cur not in org.supported_currencies:
                raise ProcuraError(
                    "UNSUPPORTED_CURRENCY",
                    f"Currency '{cur}' is not enabled for {org.name}",
                    status_code=400,
                )
            user.preferred_currency = cur
            changed["preferred_currency"] = cur
        if preferred_language is not None:
            user.preferred_language = preferred_language.strip().lower()
            changed["preferred_language"] = user.preferred_language

        if changed:
            AuditService.record(
                db,
                organisation_id=organisation_id,
                actor_type="human",
                actor_id=str(user.id),
                event_type="client_profile_updated",
                resource_type="user",
                resource_id=str(user.id),
                payload={"updated_fields": sorted(changed.keys())},
            )
            db.commit()
        return IdentityService.get_client_profile(db, user_id=user_id, organisation_id=organisation_id)

    @staticmethod
    def change_user_password(
        db: Session,
        *,
        user_id: uuid.UUID,
        organisation_id: uuid.UUID,
        current_password: str,
        new_password: str,
    ) -> None:
        user = db.scalar(select(User).where(User.id == user_id, User.organisation_id == organisation_id))
        if not user:
            raise ProcuraError("USER_NOT_FOUND", "User not found", status_code=404)
        if not verify_password(current_password, user.password_hash):
            raise ProcuraError("INVALID_CURRENT_PASSWORD", "Current password is incorrect", status_code=401)
        user.password_hash = hash_password(new_password)
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="human",
            actor_id=str(user.id),
            event_type="user_password_changed",
            resource_type="user",
            resource_id=str(user.id),
            payload={},
        )
        db.commit()
