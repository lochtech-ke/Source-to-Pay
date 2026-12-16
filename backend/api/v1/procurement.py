from __future__ import annotations

import uuid
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.core.auth import ActorContext, require_human, require_permission
from backend.core.errors import ProcuraError
from backend.database.session import get_db
from backend.models.authority import Approval
from backend.models.procurement import (
    RFQ,
    GoodsReceipt,
    PurchaseOrder,
    Requisition,
    Supplier,
    SupplierBeneficiary,
    SupplierQuotation,
)
from backend.schemas.authority import ApprovalOut
from backend.schemas.procurement import (
    GoodsReceiptCreate,
    GoodsReceiptOut,
    POCreate,
    PurchaseOrderOut,
    QuotationCreate,
    QuotationOut,
    RequisitionCreate,
    RequisitionOut,
    RFQCreate,
    RFQOut,
    SupplierBeneficiaryCreate,
    SupplierBeneficiaryOut,
    SupplierCreate,
    SupplierOut,
)
from backend.services.procurement_service import ProcurementService

suppliers_router = APIRouter(prefix="/suppliers", tags=["suppliers"])
requisitions_router = APIRouter(prefix="/procurement/requisitions", tags=["procurement"])
rfqs_router = APIRouter(prefix="/procurement/rfqs", tags=["procurement"])
pos_router = APIRouter(prefix="/purchase-orders", tags=["purchase-orders"])
grns_router = APIRouter(prefix="/goods-receipts", tags=["goods-receipts"])


@suppliers_router.post("", response_model=SupplierOut, status_code=201)
def create_supplier(
    body: SupplierCreate,
    actor: ActorContext = Depends(require_human),
    _perm: ActorContext = Depends(require_permission("suppliers", "write")),
    db: Session = Depends(get_db),
) -> Supplier:
    return ProcurementService.create_supplier(
        db, organisation_id=actor.organisation_id, actor_id=actor.actor_id, data=body
    )


@suppliers_router.get("", response_model=list[SupplierOut])
def list_suppliers(
    actor: ActorContext = Depends(require_permission("suppliers", "read")),
    db: Session = Depends(get_db),
) -> list[Supplier]:
    return list(
        db.scalars(
            select(Supplier)
            .options(selectinload(Supplier.beneficiaries))
            .where(Supplier.organisation_id == actor.organisation_id)
            .order_by(Supplier.legal_name)
        )
    )


@suppliers_router.post("/{supplier_id}/beneficiaries", response_model=SupplierBeneficiaryOut, status_code=201)
def add_beneficiary(
    supplier_id: uuid.UUID,
    body: SupplierBeneficiaryCreate,
    auto_verify: bool = Query(default=False),
    actor: ActorContext = Depends(require_human),
    _perm: ActorContext = Depends(require_permission("suppliers", "write")),
    db: Session = Depends(get_db),
) -> SupplierBeneficiary:
    # Agents can NEVER add or modify supplier beneficiary details (require_human enforced)
    return ProcurementService.add_beneficiary(
        db,
        organisation_id=actor.organisation_id,
        actor_id=actor.actor_id,
        supplier_id=supplier_id,
        data=body,
        auto_verify=auto_verify,
    )


@suppliers_router.post("/beneficiaries/{beneficiary_id}/verify", response_model=SupplierBeneficiaryOut)
def verify_beneficiary(
    beneficiary_id: uuid.UUID,
    verified: bool = Query(default=True),
    actor: ActorContext = Depends(require_human),
    _perm: ActorContext = Depends(require_permission("suppliers", "write")),
    db: Session = Depends(get_db),
) -> SupplierBeneficiary:
    return ProcurementService.verify_beneficiary(
        db, organisation_id=actor.organisation_id, actor_id=actor.actor_id, beneficiary_id=beneficiary_id, verified=verified
    )


@requisitions_router.post("", response_model=RequisitionOut, status_code=201)
def create_requisition(
    body: RequisitionCreate,
    actor: ActorContext = Depends(require_permission("requisitions", "write")),
    db: Session = Depends(get_db),
) -> Requisition:
    req, _pol_ref = ProcurementService.create_requisition(
        db,
        organisation_id=actor.organisation_id,
        actor_type=actor.actor_type,
        actor_id=actor.actor_id,
        data=body,
    )
    return req


@requisitions_router.get("", response_model=list[RequisitionOut])
def list_requisitions(
    department_id: uuid.UUID | None = Query(default=None),
    status: str | None = Query(default=None),
    actor: ActorContext = Depends(require_permission("requisitions", "read")),
    db: Session = Depends(get_db),
) -> list[Requisition]:
    stmt = select(Requisition).where(Requisition.organisation_id == actor.organisation_id)
    if department_id:
        stmt = stmt.where(Requisition.department_id == department_id)
    if status:
        stmt = stmt.where(Requisition.status == status)
    return list(db.scalars(stmt.order_by(Requisition.created_at.desc())))


@requisitions_router.post("/{requisition_id}/request-approval", response_model=ApprovalOut)
def request_requisition_approval(
    requisition_id: uuid.UUID,
    required_role: str = Query(default="finance_approver"),
    actor: ActorContext = Depends(require_permission("requisitions", "write")),
    db: Session = Depends(get_db),
) -> Approval:
    return ProcurementService.request_requisition_approval(
        db,
        organisation_id=actor.organisation_id,
        actor_id=actor.actor_id,
        requisition_id=requisition_id,
        required_role=required_role,
    )


@rfqs_router.post("", response_model=RFQOut, status_code=201)
def create_rfq(
    body: RFQCreate,
    actor: ActorContext = Depends(require_permission("rfqs", "write")),
    db: Session = Depends(get_db),
) -> RFQ:
    return ProcurementService.create_rfq(
        db,
        organisation_id=actor.organisation_id,
        actor_type=actor.actor_type,
        actor_id=actor.actor_id,
        data=body,
    )


@rfqs_router.get("", response_model=list[RFQOut])
def list_rfqs(
    actor: ActorContext = Depends(require_permission("rfqs", "read")),
    db: Session = Depends(get_db),
) -> list[RFQ]:
    return list(db.scalars(select(RFQ).where(RFQ.organisation_id == actor.organisation_id).order_by(RFQ.created_at.desc())))


@rfqs_router.post("/{rfq_id}/quotations", response_model=list[QuotationOut], status_code=201)
def submit_quotation(
    rfq_id: uuid.UUID,
    body: QuotationCreate,
    actor: ActorContext = Depends(require_permission("rfqs", "write")),
    db: Session = Depends(get_db),
) -> list[SupplierQuotation]:
    return ProcurementService.add_quotation_and_score(
        db,
        organisation_id=actor.organisation_id,
        actor_type=actor.actor_type,
        actor_id=actor.actor_id,
        rfq_id=rfq_id,
        data=body,
    )


@rfqs_router.get("/{rfq_id}/quotations", response_model=list[QuotationOut])
def list_quotations(
    rfq_id: uuid.UUID,
    actor: ActorContext = Depends(require_permission("rfqs", "read")),
    db: Session = Depends(get_db),
) -> list[SupplierQuotation]:
    rfq = db.scalar(select(RFQ).where(RFQ.id == rfq_id, RFQ.organisation_id == actor.organisation_id))
    if not rfq:
        raise ProcuraError("RFQ_NOT_FOUND", "RFQ not found", status_code=404)
    return list(
        db.scalars(
            select(SupplierQuotation)
            .where(SupplierQuotation.rfq_id == rfq_id)
            .order_by(SupplierQuotation.tco_score.desc())
        )
    )


@pos_router.post("", response_model=PurchaseOrderOut, status_code=201)
def create_purchase_order(
    body: POCreate,
    actor: ActorContext = Depends(require_permission("purchase_orders", "write")),
    db: Session = Depends(get_db),
) -> PurchaseOrder:
    return ProcurementService.create_purchase_order(
        db,
        organisation_id=actor.organisation_id,
        actor_type=actor.actor_type,
        actor_id=actor.actor_id,
        requisition_id=body.requisition_id,
        quotation_id=body.quotation_id,
    )


@pos_router.get("", response_model=list[PurchaseOrderOut])
def list_purchase_orders(
    actor: ActorContext = Depends(require_permission("purchase_orders", "read")),
    db: Session = Depends(get_db),
) -> list[PurchaseOrder]:
    return list(
        db.scalars(
            select(PurchaseOrder)
            .where(PurchaseOrder.organisation_id == actor.organisation_id)
            .order_by(PurchaseOrder.created_at.desc())
        )
    )


@grns_router.post("", response_model=GoodsReceiptOut, status_code=201)
def create_goods_receipt(
    body: GoodsReceiptCreate,
    actor: ActorContext = Depends(require_human),
    _perm: ActorContext = Depends(require_permission("goods_receipts", "write")),
    db: Session = Depends(get_db),
) -> GoodsReceipt:
    return ProcurementService.record_goods_receipt(
        db, organisation_id=actor.organisation_id, receiver_user_id=actor.actor_id, data=body
    )


@grns_router.get("", response_model=list[GoodsReceiptOut])
def list_goods_receipts(
    actor: ActorContext = Depends(require_permission("goods_receipts", "read")),
    db: Session = Depends(get_db),
) -> list[GoodsReceipt]:
    return list(
        db.scalars(
            select(GoodsReceipt)
            .where(GoodsReceipt.organisation_id == actor.organisation_id)
            .order_by(GoodsReceipt.received_at.desc())
        )
    )
