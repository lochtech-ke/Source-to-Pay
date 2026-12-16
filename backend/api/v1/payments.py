from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.auth import ActorContext, get_current_actor, require_human, require_permission
from backend.core.errors import ProcuraError
from backend.database.session import get_db
from backend.models.audit import AuditEvent
from backend.models.authority import Approval, ExposureReservation
from backend.models.finance import (
    Dispute,
    Invoice,
    PaymentAttempt,
    ReconciliationRecord,
    Transaction,
)
from backend.models.identity import Agent, Department
from backend.models.procurement import PurchaseOrder, Requisition, Supplier
from backend.schemas.authority import ApprovalDecisionRequest
from backend.schemas.finance import (
    DisputeCreate,
    DisputeOut,
    DisputeResolveRequest,
    PaymentAttemptOut,
    ReconciliationOut,
    TransactionCreateRequest,
    TransactionExecuteRequest,
    TransactionOut,
)
from backend.services.payment_service import PaymentService

transactions_router = APIRouter(prefix="/transactions", tags=["transactions"])
payments_router = APIRouter(prefix="/payments", tags=["payments"])
recon_router = APIRouter(prefix="/reconciliation", tags=["reconciliation"])
disputes_router = APIRouter(prefix="/disputes", tags=["disputes"])
analytics_router = APIRouter(prefix="/analytics", tags=["analytics"])


@transactions_router.post("", response_model=TransactionOut, status_code=201)
def create_transaction(
    body: TransactionCreateRequest,
    actor: ActorContext = Depends(require_permission("transactions", "write")),
    db: Session = Depends(get_db),
) -> Transaction:
    return PaymentService.create_and_authorise_transaction(
        db,
        organisation_id=actor.organisation_id,
        actor_type=actor.actor_type,
        actor_id=actor.actor_id,
        data=body,
    )


@transactions_router.get("", response_model=list[TransactionOut])
def list_transactions(
    actor: ActorContext = Depends(require_permission("transactions", "read")),
    db: Session = Depends(get_db),
) -> list[Transaction]:
    return list(
        db.scalars(
            select(Transaction)
            .where(Transaction.organisation_id == actor.organisation_id)
            .order_by(Transaction.created_at.desc())
        )
    )


@transactions_router.get("/{transaction_id}", response_model=TransactionOut)
def get_transaction(
    transaction_id: uuid.UUID,
    actor: ActorContext = Depends(require_permission("transactions", "read")),
    db: Session = Depends(get_db),
) -> Transaction:
    tx = db.scalar(
        select(Transaction).where(Transaction.id == transaction_id, Transaction.organisation_id == actor.organisation_id)
    )
    if not tx:
        raise ProcuraError("TRANSACTION_NOT_FOUND", "Transaction not found", status_code=404)
    return tx


@transactions_router.post("/{transaction_id}/approve", response_model=TransactionOut)
def approve_transaction(
    transaction_id: uuid.UUID,
    body: ApprovalDecisionRequest,
    actor: ActorContext = Depends(require_human),
    _perm: ActorContext = Depends(require_permission("transactions", "approve")),
    db: Session = Depends(get_db),
) -> Transaction:
    return PaymentService.approve_pending_transaction(
        db,
        organisation_id=actor.organisation_id,
        transaction_id=transaction_id,
        approver_id=actor.actor_id,
        approver_roles=actor.roles,
        approved=body.approved,
        comment=body.comment,
    )


@transactions_router.post("/{transaction_id}/execute", response_model=TransactionOut)
def execute_transaction(
    transaction_id: uuid.UUID,
    body: TransactionExecuteRequest | None = None,
    actor: ActorContext = Depends(require_permission("transactions", "write")),
    db: Session = Depends(get_db),
) -> Transaction:
    outcome = body.simulate_outcome if body else "settled"
    return PaymentService.execute_transaction(
        db,
        organisation_id=actor.organisation_id,
        actor_type=actor.actor_type,
        actor_id=actor.actor_id,
        transaction_id=transaction_id,
        simulate_outcome=outcome,
    )


@transactions_router.post("/{transaction_id}/inquire", response_model=TransactionOut)
def inquire_transaction(
    transaction_id: uuid.UUID,
    actor: ActorContext = Depends(require_permission("transactions", "read")),
    db: Session = Depends(get_db),
) -> Transaction:
    return PaymentService.inquire_and_recover(
        db,
        organisation_id=actor.organisation_id,
        actor_type=actor.actor_type,
        actor_id=actor.actor_id,
        transaction_id=transaction_id,
    )


@transactions_router.get("/{transaction_id}/timeline")
def transaction_timeline(
    transaction_id: uuid.UUID,
    actor: ActorContext = Depends(require_permission("transactions", "read")),
    db: Session = Depends(get_db),
) -> dict:
    tx = db.scalar(
        select(Transaction).where(Transaction.id == transaction_id, Transaction.organisation_id == actor.organisation_id)
    )
    if not tx:
        raise ProcuraError("TRANSACTION_NOT_FOUND", "Transaction not found", status_code=404)
    events = list(
        db.scalars(
            select(AuditEvent)
            .where(
                AuditEvent.organisation_id == actor.organisation_id,
                (AuditEvent.transaction_reference == tx.transaction_reference) | (AuditEvent.resource_id == str(tx.id)),
            )
            .order_by(AuditEvent.seq_number.asc())
        )
    )
    attempts = list(
        db.scalars(
            select(PaymentAttempt)
            .where(PaymentAttempt.transaction_id == tx.id)
            .order_by(PaymentAttempt.attempt_number.asc())
        )
    )
    return {
        "transaction_reference": tx.transaction_reference,
        "state": tx.state,
        "amount": str(tx.amount),
        "currency": tx.currency,
        "provider_reference": tx.provider_reference,
        "attempts": [
            {
                "attempt_number": a.attempt_number,
                "adapter_name": a.adapter_name,
                "is_sandbox": a.is_sandbox,
                "status": a.status,
                "provider_reference": a.provider_reference,
            }
            for a in attempts
        ],
        "audit_events": [
            {
                "seq_number": e.seq_number,
                "event_type": e.event_type,
                "actor_type": e.actor_type,
                "actor_id": e.actor_id,
                "created_at": e.created_at.isoformat(),
                "payload": e.payload,
            }
            for e in events
        ],
    }


@payments_router.get("", response_model=list[PaymentAttemptOut])
def list_payment_attempts(
    actor: ActorContext = Depends(require_permission("payments", "read")),
    db: Session = Depends(get_db),
) -> list[PaymentAttempt]:
    return list(
        db.scalars(
            select(PaymentAttempt)
            .where(PaymentAttempt.organisation_id == actor.organisation_id)
            .order_by(PaymentAttempt.submitted_at.desc())
        )
    )


@recon_router.post("/{transaction_id}", response_model=ReconciliationOut)
def reconcile_transaction(
    transaction_id: uuid.UUID,
    actor: ActorContext = Depends(require_permission("reconciliation", "write")),
    db: Session = Depends(get_db),
) -> ReconciliationRecord:
    return PaymentService.reconcile_transaction(
        db,
        organisation_id=actor.organisation_id,
        actor_type=actor.actor_type,
        actor_id=actor.actor_id,
        transaction_id=transaction_id,
    )


@recon_router.get("", response_model=list[ReconciliationOut])
def list_reconciliations(
    actor: ActorContext = Depends(require_permission("reconciliation", "read")),
    db: Session = Depends(get_db),
) -> list[ReconciliationRecord]:
    return list(
        db.scalars(
            select(ReconciliationRecord)
            .where(ReconciliationRecord.organisation_id == actor.organisation_id)
            .order_by(ReconciliationRecord.reconciled_at.desc())
        )
    )


@disputes_router.post("", response_model=DisputeOut, status_code=201)
def open_dispute(
    body: DisputeCreate,
    actor: ActorContext = Depends(require_human),
    db: Session = Depends(get_db),
) -> Dispute:
    return PaymentService.open_dispute(
        db, organisation_id=actor.organisation_id, actor_id=actor.actor_id, data=body
    )


@disputes_router.get("", response_model=list[DisputeOut])
def list_disputes(
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> list[Dispute]:
    return list(
        db.scalars(
            select(Dispute)
            .where(Dispute.organisation_id == actor.organisation_id)
            .order_by(Dispute.opened_at.desc())
        )
    )


@disputes_router.post("/{dispute_id}/resolve", response_model=DisputeOut)
def resolve_dispute(
    dispute_id: uuid.UUID,
    body: DisputeResolveRequest,
    actor: ActorContext = Depends(require_human),
    db: Session = Depends(get_db),
) -> Dispute:
    return PaymentService.resolve_dispute(
        db,
        organisation_id=actor.organisation_id,
        arbiter_id=actor.actor_id,
        dispute_id=dispute_id,
        data=body,
    )


@analytics_router.get("/overview")
def overview_metrics(
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> dict:
    org_id = actor.organisation_id
    settled_spend = db.scalar(
        select(func.coalesce(func.sum(Transaction.amount), 0)).where(
            Transaction.organisation_id == org_id, Transaction.state == "SETTLED"
        )
    ) or Decimal("0.00")
    total_budget = db.scalar(
        select(func.coalesce(func.sum(Department.budget_allocated), 0)).where(Department.organisation_id == org_id)
    ) or Decimal("0.00")
    committed_budget = db.scalar(
        select(func.coalesce(func.sum(ExposureReservation.amount), 0)).where(
            ExposureReservation.organisation_id == org_id,
            ExposureReservation.status.in_(("reserved", "committed")),
        )
    ) or Decimal("0.00")

    outstanding_pos = db.scalar(
        select(func.count(PurchaseOrder.id)).where(
            PurchaseOrder.organisation_id == org_id, PurchaseOrder.status != "closed"
        )
    ) or 0
    pending_reqs = db.scalar(
        select(func.count(Requisition.id)).where(
            Requisition.organisation_id == org_id, Requisition.status.in_(("draft", "validated", "pending_approval", "sourcing"))
        )
    ) or 0
    outstanding_invoices = db.scalar(
        select(func.count(Invoice.id)).where(Invoice.organisation_id == org_id, Invoice.status != "paid")
    ) or 0
    awaiting_payment_approval = db.scalar(
        select(func.count(Transaction.id)).where(
            Transaction.organisation_id == org_id, Transaction.state == "PENDING_APPROVAL"
        )
    ) or 0
    processing_payments = db.scalar(
        select(func.count(Transaction.id)).where(
            Transaction.organisation_id == org_id, Transaction.state.in_(("SUBMITTED", "PROCESSING", "UNDER_INVESTIGATION"))
        )
    ) or 0
    settled_payments = db.scalar(
        select(func.count(Transaction.id)).where(Transaction.organisation_id == org_id, Transaction.state == "SETTLED")
    ) or 0
    active_agents = db.scalar(
        select(func.count(Agent.id)).where(Agent.organisation_id == org_id, Agent.status == "active")
    ) or 0
    open_exceptions = db.scalar(
        select(func.count(Invoice.id)).where(
            Invoice.organisation_id == org_id, Invoice.three_way_match_status == "discrepancy"
        )
    ) or 0
    flagged_suppliers = db.scalar(
        select(func.count(Supplier.id)).where(
            Supplier.organisation_id == org_id, Supplier.sanctions_status != "clear"
        )
    ) or 0
    pending_approvals = db.scalar(
        select(func.count(Approval.id)).where(Approval.organisation_id == org_id, Approval.decision == "pending")
    ) or 0

    utilization_pct = (
        round(float(Decimal(str(committed_budget)) / Decimal(str(total_budget)) * 100), 2)
        if Decimal(str(total_budget)) > 0
        else 0.0
    )

    return {
        "total_procurement_spend": str(settled_spend),
        "total_budget_allocated": str(total_budget),
        "budget_committed": str(committed_budget),
        "budget_utilisation_pct": utilization_pct,
        "outstanding_purchase_orders": int(outstanding_pos),
        "pending_procurement_requests": int(pending_reqs),
        "outstanding_invoices": int(outstanding_invoices),
        "payments_awaiting_approval": int(awaiting_payment_approval),
        "payments_processing": int(processing_payments),
        "settled_payments": int(settled_payments),
        "active_agents": int(active_agents),
        "open_exceptions": int(open_exceptions),
        "flagged_suppliers": int(flagged_suppliers),
        "pending_approvals": int(pending_approvals),
    }
