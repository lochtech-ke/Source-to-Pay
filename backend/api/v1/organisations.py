from __future__ import annotations

import uuid
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.audit.service import AuditService
from backend.core.auth import ActorContext, enforce_tenant, get_current_actor, require_human, require_permission
from backend.core.errors import ProcuraError
from backend.database.session import get_db
from backend.models.identity import Department, Organisation, Role, User, UserRole
from backend.schemas.identity import (
    ClientProfileOut,
    ClientProfileUpdate,
    DepartmentCreate,
    DepartmentOut,
    OrganisationCreate,
    OrganisationOut,
    PasswordChangeRequest,
    UserCreate,
    UserOut,
)
from backend.services.identity_service import IdentityService

org_router = APIRouter(prefix="/organisations", tags=["organisations"])
dept_router = APIRouter(prefix="/departments", tags=["departments"])
user_router = APIRouter(prefix="/users", tags=["users"])


@org_router.post("", response_model=OrganisationOut, status_code=201)
def register_organisation(body: OrganisationCreate, db: Session = Depends(get_db)) -> Organisation:
    org, _admin = IdentityService.bootstrap_organisation(
        db,
        name=body.name,
        slug=body.slug,
        registration_number=body.registration_number,
        country_code=body.country_code,
        base_currency=body.base_currency,
        supported_currencies=body.supported_currencies,
        admin_email=body.admin_email,
        admin_full_name=body.admin_full_name,
        admin_password=body.admin_password,
    )
    return org


@org_router.get("/current", response_model=OrganisationOut)
def get_current_organisation(
    actor: ActorContext = Depends(get_current_actor), db: Session = Depends(get_db)
) -> Organisation:
    org = db.scalar(select(Organisation).where(Organisation.id == actor.organisation_id))
    if not org:
        raise ProcuraError("ORG_NOT_FOUND", "Organisation not found", status_code=404)
    return org


@org_router.get("/{org_id}", response_model=OrganisationOut)
def get_organisation(
    org_id: uuid.UUID, actor: ActorContext = Depends(get_current_actor), db: Session = Depends(get_db)
) -> Organisation:
    enforce_tenant(actor, org_id)
    org = db.scalar(select(Organisation).where(Organisation.id == org_id))
    if not org:
        raise ProcuraError("ORG_NOT_FOUND", "Organisation not found", status_code=404)
    return org


@dept_router.post("", response_model=DepartmentOut, status_code=201)
def create_department(
    body: DepartmentCreate,
    actor: ActorContext = Depends(require_human),
    _perm: ActorContext = Depends(require_permission("departments", "write")),
    db: Session = Depends(get_db),
) -> Department:
    if db.scalar(
        select(Department).where(
            Department.organisation_id == actor.organisation_id, Department.cost_center == body.cost_center
        )
    ):
        raise ProcuraError("COST_CENTER_EXISTS", "Cost center already exists in tenant", status_code=409)
    dept = Department(
        organisation_id=actor.organisation_id,
        code=body.code,
        name=body.name,
        cost_center=body.cost_center,
        budget_allocated=body.budget_allocated,
        budget_currency=body.budget_currency.upper(),
    )
    db.add(dept)
    db.flush()
    AuditService.record(
        db,
        organisation_id=actor.organisation_id,
        actor_type="human",
        actor_id=str(actor.actor_id),
        event_type="department_created",
        resource_type="department",
        resource_id=str(dept.id),
        payload={"cost_center": dept.cost_center, "budget_allocated": str(dept.budget_allocated)},
    )
    db.commit()
    db.refresh(dept)
    return dept


@dept_router.get("", response_model=list[DepartmentOut])
def list_departments(
    actor: ActorContext = Depends(get_current_actor), db: Session = Depends(get_db)
) -> list[Department]:
    return list(
        db.scalars(select(Department).where(Department.organisation_id == actor.organisation_id).order_by(Department.code))
    )


@user_router.post("", response_model=UserOut, status_code=201)
def create_user(
    body: UserCreate,
    actor: ActorContext = Depends(require_human),
    _perm: ActorContext = Depends(require_permission("users", "write")),
    db: Session = Depends(get_db),
) -> UserOut:
    user, roles = IdentityService.create_user(
        db,
        organisation_id=actor.organisation_id,
        actor_id=actor.actor_id,
        email=body.email,
        full_name=body.full_name,
        password=body.password,
        department_id=body.department_id,
        role_names=body.role_names,
    )
    return UserOut(
        id=user.id,
        organisation_id=user.organisation_id,
        department_id=user.department_id,
        email=user.email,
        full_name=user.full_name,
        status=user.status,
        roles=roles,
    )


@user_router.get("", response_model=list[UserOut])
def list_users(
    actor: ActorContext = Depends(require_permission("users", "read")),
    db: Session = Depends(get_db),
) -> list[UserOut]:
    users = list(db.scalars(select(User).where(User.organisation_id == actor.organisation_id)))
    out: list[UserOut] = []
    for u in users:
        role_names = list(
            db.scalars(
                select(Role.name)
                .join(UserRole, UserRole.role_id == Role.id)
                .where(UserRole.user_id == u.id)
            )
        )
        out.append(
            UserOut(
                id=u.id,
                organisation_id=u.organisation_id,
                department_id=u.department_id,
                email=u.email,
                full_name=u.full_name,
                status=u.status,
                roles=sorted(role_names),
            )
        )
    return out


@user_router.get("/me", response_model=ClientProfileOut)
def get_my_client_profile(
    actor: ActorContext = Depends(require_human),
    db: Session = Depends(get_db),
) -> dict:
    return IdentityService.get_client_profile(db, user_id=actor.actor_id, organisation_id=actor.organisation_id)


@user_router.patch("/me", response_model=ClientProfileOut)
def update_my_client_profile(
    body: ClientProfileUpdate,
    actor: ActorContext = Depends(require_human),
    db: Session = Depends(get_db),
) -> dict:
    return IdentityService.update_client_profile(
        db,
        user_id=actor.actor_id,
        organisation_id=actor.organisation_id,
        full_name=body.full_name,
        job_title=body.job_title,
        phone=body.phone,
        preferred_currency=body.preferred_currency,
        preferred_language=body.preferred_language,
    )


@user_router.post("/me/password")
def change_my_password(
    body: PasswordChangeRequest,
    actor: ActorContext = Depends(require_human),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    IdentityService.change_user_password(
        db,
        user_id=actor.actor_id,
        organisation_id=actor.organisation_id,
        current_password=body.current_password,
        new_password=body.new_password,
    )
    return {"status": "password_updated"}
