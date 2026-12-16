from __future__ import annotations

import uuid
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.auth import ActorContext, require_human, require_permission
from backend.database.session import get_db
from backend.models.finance import Invoice
from backend.schemas.finance import InvoiceCreate, InvoiceExceptionApproveRequest, InvoiceOut
from backend.services.invoice_service import InvoiceService

router = APIRouter(prefix="/invoices", tags=["invoices"])


@router.post("", response_model=InvoiceOut, status_code=201)
def capture_invoice(
    body: InvoiceCreate,
    actor: ActorContext = Depends(require_permission("invoices", "write")),
    db: Session = Depends(get_db),
) -> Invoice:
    return InvoiceService.capture_and_match(
        db,
        organisation_id=actor.organisation_id,
        actor_type=actor.actor_type,
        actor_id=actor.actor_id,
        data=body,
    )


@router.get("", response_model=list[InvoiceOut])
def list_invoices(
    actor: ActorContext = Depends(require_permission("invoices", "read")),
    db: Session = Depends(get_db),
) -> list[Invoice]:
    return list(
        db.scalars(
            select(Invoice)
            .where(Invoice.organisation_id == actor.organisation_id)
            .order_by(Invoice.created_at.desc())
        )
    )


@router.post("/{invoice_id}/approve-exception", response_model=InvoiceOut)
def approve_invoice_exception(
    invoice_id: uuid.UUID,
    body: InvoiceExceptionApproveRequest,
    actor: ActorContext = Depends(require_human),
    _perm: ActorContext = Depends(require_permission("invoices", "approve")),
    db: Session = Depends(get_db),
) -> Invoice:
    return InvoiceService.approve_exception(
        db,
        organisation_id=actor.organisation_id,
        approver_id=actor.actor_id,
        invoice_id=invoice_id,
        comment=body.comment,
    )
