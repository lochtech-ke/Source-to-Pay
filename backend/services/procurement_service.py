from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from backend.agents.specialists import ProcurementAgent, SourcingAgent
from backend.audit.service import AuditService
from backend.core.errors import ProcuraError
from backend.core.security import encrypt_sensitive_json, sha256_hex, utcnow
from backend.models.authority import Approval, ExposureReservation
from backend.models.identity import Department
from backend.models.procurement import (
    RFQ,
    GoodsReceipt,
    PurchaseOrder,
    Requisition,
    Supplier,
    SupplierBeneficiary,
    SupplierQuotation,
)
from backend.policies.engine import PolicyEngine, PolicyEvaluationInput
from backend.schemas.procurement import (
    GoodsReceiptCreate,
    QuotationCreate,
    RequisitionCreate,
    RFQCreate,
    SupplierBeneficiaryCreate,
    SupplierCreate,
)
from backend.services.authority_service import ApprovalService

CATEGORY_TAXONOMY: dict[str, tuple[str, str]] = {
    "office_supplies": ("44120000", "office_supplies"),
    "it_equipment": ("43210000", "it_equipment"),
    "software": ("43230000", "software"),
    "logistics": ("78100000", "logistics"),
    "food_supplies": ("50000000", "food_supplies"),
    "construction": ("72000000", "construction"),
    "energy_equipment": ("26000000", "energy_equipment"),
    "machinery_fleet": ("25000000", "machinery_fleet"),
    "legal_services": ("80120000", "legal_services"),
    "gift_cards": ("00000000", "gift_cards"),
}


def classify_category(text: str, explicit: str | None = None) -> tuple[str, str]:
    if explicit and explicit in CATEGORY_TAXONOMY:
        return CATEGORY_TAXONOMY[explicit]
    low = text.lower()
    if any(k in low for k in ("gift card", "voucher", "cash equivalent")):
        return CATEGORY_TAXONOMY["gift_cards"]
    if any(k in low for k in ("legal", "lawyer", "counsel")):
        return CATEGORY_TAXONOMY["legal_services"]
    if any(k in low for k in ("construction", "water works", "earth movement", "compaction", "building")):
        return CATEGORY_TAXONOMY["construction"]
    if any(k in low for k in ("pv power", "solar", "generator", "transformer")):
        return CATEGORY_TAXONOMY["energy_equipment"]
    if any(k in low for k in ("truck", "crane", "vehicle", "meter testing")):
        return CATEGORY_TAXONOMY["machinery_fleet"]
    if any(k in low for k in ("beef", "maize", "fruits", "rice", "sugar", "milk", "food")):
        return CATEGORY_TAXONOMY["food_supplies"]
    if any(k in low for k in ("laptop", "monitor", "printer", "server", "it")):
        return CATEGORY_TAXONOMY["it_equipment"]
    if any(k in low for k in ("software", "saas", "license")):
        return CATEGORY_TAXONOMY["software"]
    if any(k in low for k in ("freight", "courier", "logistics")):
        return CATEGORY_TAXONOMY["logistics"]
    return CATEGORY_TAXONOMY["office_supplies"]


class ProcurementService:
    @staticmethod
    def create_supplier(
        db: Session, *, organisation_id: uuid.UUID, actor_id: uuid.UUID, data: SupplierCreate
    ) -> Supplier:
        if db.scalar(
            select(Supplier).where(
                Supplier.organisation_id == organisation_id, Supplier.supplier_code == data.supplier_code
            )
        ):
            raise ProcuraError("SUPPLIER_EXISTS", "Supplier code already exists", status_code=409)
        sup = Supplier(
            organisation_id=organisation_id,
            supplier_code=data.supplier_code,
            legal_name=data.legal_name,
            registration_number=data.registration_number,
            tax_pin=data.tax_pin,
            country_code=data.country_code.upper(),
            categories=data.categories,
            kyb_status=data.kyb_status,
            sanctions_status=data.sanctions_status,
        )
        db.add(sup)
        db.flush()
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="human",
            actor_id=str(actor_id),
            event_type="supplier_onboarded",
            resource_type="supplier",
            resource_id=str(sup.id),
            payload={"supplier_code": sup.supplier_code, "kyb_status": sup.kyb_status},
        )
        db.commit()
        db.refresh(sup)
        return sup

    @staticmethod
    def add_beneficiary(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        actor_id: uuid.UUID,
        supplier_id: uuid.UUID,
        data: SupplierBeneficiaryCreate,
        auto_verify: bool = False,
    ) -> SupplierBeneficiary:
        sup = db.scalar(select(Supplier).where(Supplier.id == supplier_id, Supplier.organisation_id == organisation_id))
        if not sup:
            raise ProcuraError("SUPPLIER_NOT_FOUND", "Supplier not found", status_code=404)
        acct_hash = sha256_hex(
            {
                "supplier_id": str(supplier_id),
                "rail_type": data.rail_type,
                "account_number": data.account_number,
                "bank_code": data.bank_or_paybill_code,
                "currency": data.currency.upper(),
            }
        )
        encrypted = encrypt_sensitive_json(
            {"account_number": data.account_number, "bank_or_paybill_code": data.bank_or_paybill_code}
        )
        ben = SupplierBeneficiary(
            organisation_id=organisation_id,
            supplier_id=supplier_id,
            rail_type=data.rail_type,
            account_label=data.account_label,
            encrypted_account_details=encrypted,
            account_hash=acct_hash,
            currency=data.currency.upper(),
            bank_country=data.bank_country.upper(),
            verification_status="verified" if auto_verify else "pending",
            verified_by=actor_id if auto_verify else None,
            verified_at=utcnow() if auto_verify else None,
        )
        db.add(ben)
        db.flush()
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="human",
            actor_id=str(actor_id),
            event_type="supplier_beneficiary_added",
            resource_type="supplier_beneficiary",
            resource_id=str(ben.id),
            payload={"supplier_id": str(supplier_id), "rail_type": data.rail_type, "verification_status": ben.verification_status},
        )
        db.commit()
        db.refresh(ben)
        return ben

    @staticmethod
    def verify_beneficiary(
        db: Session, *, organisation_id: uuid.UUID, actor_id: uuid.UUID, beneficiary_id: uuid.UUID, verified: bool
    ) -> SupplierBeneficiary:
        ben = db.scalar(
            select(SupplierBeneficiary).where(
                SupplierBeneficiary.id == beneficiary_id, SupplierBeneficiary.organisation_id == organisation_id
            )
        )
        if not ben:
            raise ProcuraError("BENEFICIARY_NOT_FOUND", "Beneficiary not found", status_code=404)
        ben.verification_status = "verified" if verified else "rejected"
        ben.verified_by = actor_id
        ben.verified_at = utcnow()
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="human",
            actor_id=str(actor_id),
            event_type="supplier_beneficiary_verified",
            resource_type="supplier_beneficiary",
            resource_id=str(ben.id),
            payload={"verification_status": ben.verification_status},
        )
        db.commit()
        db.refresh(ben)
        return ben

    @staticmethod
    def create_requisition(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        actor_type: str,
        actor_id: uuid.UUID,
        data: RequisitionCreate,
    ) -> tuple[Requisition, str]:
        dept = db.scalar(
            select(Department).where(Department.id == data.department_id, Department.organisation_id == organisation_id)
        )
        if not dept:
            raise ProcuraError("DEPARTMENT_NOT_FOUND", "Department not found", status_code=404)

        requester_id = data.requester_id or (actor_id if actor_type == "human" else None)
        if not requester_id:
            raise ProcuraError("REQUESTER_REQUIRED", "requester_id is required when initiated by an agent", status_code=400)

        injection_flags: list[str] = []
        if data.raw_prompt and (not data.title or not data.estimated_amount or not data.quantity):
            draft, injection_flags = ProcurementAgent.interpret_request(data.raw_prompt)
            title = data.title or draft.title
            description = data.description or draft.description
            quantity = data.quantity or draft.quantity
            unit = draft.unit if data.unit == "units" else data.unit
            estimated_amount = data.estimated_amount or draft.estimated_amount
            currency = (data.currency or draft.currency).upper()
            needed_by = data.needed_by_date or draft.needed_by_date
            cat_hint = data.category_name or draft.category_name
        else:
            if not data.title or not data.description or not data.quantity or not data.estimated_amount:
                raise ProcuraError("INCOMPLETE_REQUISITION", "Provide raw_prompt or complete structured fields", status_code=400)
            title = data.title
            description = data.description
            quantity = data.quantity
            unit = data.unit
            estimated_amount = data.estimated_amount
            currency = data.currency.upper()
            needed_by = data.needed_by_date or (dt.date.today() + dt.timedelta(days=14))
            cat_hint = data.category_name

        cat_code, cat_name = classify_category(f"{title} {description}", cat_hint)

        # Budget & Policy pre-check
        used_budget = db.scalar(
            select(func.coalesce(func.sum(ExposureReservation.amount), 0)).where(
                ExposureReservation.department_id == dept.id,
                ExposureReservation.status.in_(("reserved", "committed")),
            )
        ) or Decimal("0")
        budget_ok = (Decimal(str(used_budget)) + estimated_amount) <= dept.budget_allocated

        decision = PolicyEngine.evaluate(
            db,
            PolicyEvaluationInput(
                organisation_id=organisation_id,
                tenant_status="active",
                agent_id=actor_id if actor_type == "agent" else None,
                category=cat_name,
                budget_sufficient=budget_ok,
                approval_satisfied=True,  # Intake check; DoA approval follows sourcing
                amount=estimated_amount,
                subject_type="requisition",
                subject_id="intake",
            ),
        )
        if decision.outcome == "DENY":
            raise ProcuraError(
                "POLICY_DENIED",
                f"Requisition blocked by policy: {', '.join(decision.reason_codes)}",
                status_code=403,
            )

        req = Requisition(
            organisation_id=organisation_id,
            reference=f"REQ-{uuid.uuid4().hex[:8].upper()}",
            department_id=dept.id,
            requester_id=requester_id,
            initiated_by_agent_id=actor_id if actor_type == "agent" else None,
            title=title,
            description=description,
            raw_prompt=data.raw_prompt,
            category_code=cat_code,
            category_name=cat_name,
            quantity=quantity,
            unit=unit,
            estimated_amount=estimated_amount,
            currency=currency,
            delivery_country=data.delivery_country.upper(),
            needed_by_date=needed_by,
            status="validated",
        )
        db.add(req)
        db.flush()

        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type=actor_type,
            actor_id=str(actor_id),
            event_type="requisition_created",
            resource_type="requisition",
            resource_id=str(req.id),
            policy_version=decision.policy_version,
            payload={
                "reference": req.reference,
                "category": cat_name,
                "estimated_amount": str(estimated_amount),
                "injection_flags": injection_flags,
            },
        )
        db.commit()
        db.refresh(req)
        return req, decision.decision_reference

    @staticmethod
    def create_rfq(
        db: Session, *, organisation_id: uuid.UUID, actor_type: str, actor_id: uuid.UUID, data: RFQCreate
    ) -> RFQ:
        req = db.scalar(
            select(Requisition).where(Requisition.id == data.requisition_id, Requisition.organisation_id == organisation_id)
        )
        if not req:
            raise ProcuraError("REQUISITION_NOT_FOUND", "Requisition not found", status_code=404)

        suppliers = list(
            db.scalars(
                select(Supplier).where(
                    Supplier.organisation_id == organisation_id, Supplier.id.in_(data.supplier_ids)
                )
            )
        )
        if len(suppliers) != len(set(data.supplier_ids)):
            raise ProcuraError("SUPPLIER_NOT_FOUND", "One or more suppliers not found in tenant", status_code=404)
        eligible_ids = [
            str(s.id) for s in suppliers if s.status == "active" and s.kyb_status == "verified" and s.sanctions_status == "clear"
        ]
        if not eligible_ids:
            raise ProcuraError("NO_ELIGIBLE_SUPPLIERS", "No KYB-verified, sanctions-clear suppliers provided", status_code=400)

        rfq = RFQ(
            organisation_id=organisation_id,
            requisition_id=req.id,
            reference=f"RFQ-{uuid.uuid4().hex[:8].upper()}",
            invited_supplier_ids=eligible_ids,
            due_at=utcnow() + dt.timedelta(days=data.due_days),
            status="open",
            created_by_agent_id=actor_id if actor_type == "agent" else None,
        )
        req.status = "sourcing"
        db.add(rfq)
        db.flush()
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type=actor_type,
            actor_id=str(actor_id),
            event_type="rfq_issued",
            resource_type="rfq",
            resource_id=str(rfq.id),
            payload={"reference": rfq.reference, "suppliers": eligible_ids},
        )
        db.commit()
        db.refresh(rfq)
        return rfq

    @staticmethod
    def add_quotation_and_score(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        actor_type: str,
        actor_id: uuid.UUID,
        rfq_id: uuid.UUID,
        data: QuotationCreate,
    ) -> list[SupplierQuotation]:
        rfq = db.scalar(select(RFQ).where(RFQ.id == rfq_id, RFQ.organisation_id == organisation_id))
        if not rfq:
            raise ProcuraError("RFQ_NOT_FOUND", "RFQ not found", status_code=404)
        req = db.scalar(select(Requisition).where(Requisition.id == rfq.requisition_id))
        assert req is not None

        if str(data.supplier_id) not in rfq.invited_supplier_ids:
            raise ProcuraError("SUPPLIER_NOT_INVITED", "Supplier was not invited to this RFQ", status_code=400)

        total = (data.unit_price * req.quantity) + data.tax_amount + data.shipping_amount
        quot = SupplierQuotation(
            organisation_id=organisation_id,
            rfq_id=rfq.id,
            supplier_id=data.supplier_id,
            unit_price=data.unit_price,
            tax_amount=data.tax_amount,
            shipping_amount=data.shipping_amount,
            total_amount=total,
            currency=data.currency.upper(),
            lead_time_days=data.lead_time_days,
            payment_terms_days=data.payment_terms_days,
            raw_document_ref=data.raw_document_ref,
        )
        db.add(quot)
        db.flush()

        all_quots = list(db.scalars(select(SupplierQuotation).where(SupplierQuotation.rfq_id == rfq.id)))
        scored = SourcingAgent.score_quotations(
            [
                {
                    "id": q.id,
                    "total_amount": q.total_amount,
                    "lead_time_days": q.lead_time_days,
                    "payment_terms_days": q.payment_terms_days,
                }
                for q in all_quots
            ]
        )
        score_map = {item["id"]: item for item in scored}
        for q in all_quots:
            q.tco_score = score_map[q.id]["tco_score"]
            q.is_recommended = score_map[q.id]["is_recommended"]

        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type=actor_type,
            actor_id=str(actor_id),
            event_type="quotation_evaluated",
            resource_type="rfq",
            resource_id=str(rfq.id),
            payload={"quotation_id": str(quot.id), "total_amount": str(total)},
        )
        db.commit()
        return list(db.scalars(select(SupplierQuotation).where(SupplierQuotation.rfq_id == rfq.id).order_by(SupplierQuotation.tco_score.desc())))

    @staticmethod
    def request_requisition_approval(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        actor_id: uuid.UUID,
        requisition_id: uuid.UUID,
        required_role: str = "finance_approver",
    ) -> Approval:
        req = db.scalar(
            select(Requisition).where(Requisition.id == requisition_id, Requisition.organisation_id == organisation_id)
        )
        if not req:
            raise ProcuraError("REQUISITION_NOT_FOUND", "Requisition not found", status_code=404)
        req.status = "pending_approval"
        db.flush()
        return ApprovalService.request_approval(
            db,
            organisation_id=organisation_id,
            subject_type="requisition",
            subject_id=req.id,
            required_role=required_role,
            requester_user_id=req.requester_id,
            requested_by_actor=str(actor_id),
        )

    @staticmethod
    def create_purchase_order(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        actor_type: str,
        actor_id: uuid.UUID,
        requisition_id: uuid.UUID,
        quotation_id: uuid.UUID,
    ) -> PurchaseOrder:
        req = db.scalar(
            select(Requisition).where(Requisition.id == requisition_id, Requisition.organisation_id == organisation_id)
        )
        if not req:
            raise ProcuraError("REQUISITION_NOT_FOUND", "Requisition not found", status_code=404)
        quot = db.scalar(
            select(SupplierQuotation).where(
                SupplierQuotation.id == quotation_id, SupplierQuotation.organisation_id == organisation_id
            )
        )
        if not quot:
            raise ProcuraError("QUOTATION_NOT_FOUND", "Quotation not found", status_code=404)

        approval = db.scalar(
            select(Approval)
            .where(
                Approval.organisation_id == organisation_id,
                Approval.subject_type == "requisition",
                Approval.subject_id == req.id,
            )
            .order_by(Approval.created_at.desc())
            .limit(1)
        )
        if not approval or approval.decision != "approved":
            raise ProcuraError(
                "APPROVAL_REQUIRED",
                "An approved DoA approval is required before issuing a Purchase Order",
                status_code=403,
            )

        quot.status = "selected"
        req.status = "po_issued"
        po = PurchaseOrder(
            organisation_id=organisation_id,
            po_number=f"PO-{uuid.uuid4().hex[:8].upper()}",
            requisition_id=req.id,
            quotation_id=quot.id,
            supplier_id=quot.supplier_id,
            quantity=req.quantity,
            unit_price=quot.unit_price,
            total_amount=quot.total_amount,
            currency=quot.currency,
            payment_terms_days=quot.payment_terms_days,
            delivery_country=req.delivery_country,
            status="issued",
            approved_by=approval.approver_user_id,
        )
        db.add(po)
        db.flush()
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type=actor_type,
            actor_id=str(actor_id),
            event_type="purchase_order_issued",
            resource_type="purchase_order",
            resource_id=str(po.id),
            payload={"po_number": po.po_number, "total_amount": str(po.total_amount), "currency": po.currency},
        )
        db.commit()
        db.refresh(po)
        return po

    @staticmethod
    def record_goods_receipt(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        receiver_user_id: uuid.UUID,
        data: GoodsReceiptCreate,
    ) -> GoodsReceipt:
        po = db.scalar(
            select(PurchaseOrder).where(
                PurchaseOrder.id == data.purchase_order_id, PurchaseOrder.organisation_id == organisation_id
            )
        )
        if not po:
            raise ProcuraError("PO_NOT_FOUND", "Purchase order not found", status_code=404)

        already_received = db.scalar(
            select(func.coalesce(func.sum(GoodsReceipt.quantity_received), 0)).where(
                GoodsReceipt.purchase_order_id == po.id, GoodsReceipt.quality_accepted.is_(True)
            )
        ) or 0
        if int(already_received) + data.quantity_received > po.quantity:
            raise ProcuraError("OVER_DELIVERY", "Received quantity exceeds PO ordered quantity", status_code=400)

        grn = GoodsReceipt(
            organisation_id=organisation_id,
            grn_number=f"GRN-{uuid.uuid4().hex[:8].upper()}",
            purchase_order_id=po.id,
            received_by=receiver_user_id,
            quantity_received=data.quantity_received,
            quality_accepted=data.quality_accepted,
            notes=data.notes,
            evidence_ref=data.evidence_ref,
        )
        db.add(grn)
        if data.quality_accepted:
            new_total = int(already_received) + data.quantity_received
            po.status = "received" if new_total == po.quantity else "partially_received"
            po.version += 1

        db.flush()
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="human",
            actor_id=str(receiver_user_id),
            event_type="goods_receipt_recorded",
            resource_type="goods_receipt",
            resource_id=str(grn.id),
            payload={"grn_number": grn.grn_number, "po_id": str(po.id), "qty": data.quantity_received, "accepted": data.quality_accepted},
        )
        db.commit()
        db.refresh(grn)
        return grn
