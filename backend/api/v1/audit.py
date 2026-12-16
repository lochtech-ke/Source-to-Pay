from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.audit.service import AuditService
from backend.core.auth import ActorContext, require_permission
from backend.database.session import get_db
from backend.models.audit import AuditEvent
from backend.schemas.identity import AuditEventOut

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("", response_model=list[AuditEventOut])
def list_audit_events(
    limit: int = Query(default=100, ge=1, le=500),
    transaction_reference: str | None = Query(default=None),
    actor: ActorContext = Depends(require_permission("audit", "read")),
    db: Session = Depends(get_db),
) -> list[AuditEvent]:
    stmt = select(AuditEvent).where(AuditEvent.organisation_id == actor.organisation_id)
    if transaction_reference:
        stmt = stmt.where(AuditEvent.transaction_reference == transaction_reference)
    stmt = stmt.order_by(AuditEvent.seq_number.desc()).limit(limit)
    return list(db.scalars(stmt))


@router.get("/verify")
def verify_audit_chain(
    actor: ActorContext = Depends(require_permission("audit", "read")),
    db: Session = Depends(get_db),
) -> dict:
    valid, count, error = AuditService.verify_chain(db, actor.organisation_id)
    return {"chain_valid": valid, "events_checked": count, "error": error}
