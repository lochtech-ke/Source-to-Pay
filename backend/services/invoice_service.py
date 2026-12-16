from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.audit.service import AuditService
from backend.core.errors import ProcuraError
from backend.integrations.document_extractor import get_document_extractor
from backend.models.finance import Invoice
from backend.models.procurement import (
    GoodsReceipt,
    PurchaseOrder,
    Supplier,
    SupplierBeneficiary,
)
from backend.schemas.finance import InvoiceCreate

MATCH_TOLERANCE = Decimal("0.02")  # 2% tolerance on unit price / total


class InvoiceService:
    @staticmethod
    def capture_and_match(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        actor_type: str,
        actor_id: uuid.UUID,
        data: InvoiceCreate,
    ) -> Invoice:
        # 1. Duplicate invoice detection
        dup = db.scalar(
            select(Invoice).where(
                Invoice.organisation_id == organisation_id,
                Invoice.supplier_id == data.supplier_id,
                Invoice.invoice_number == data.invoice_number,
            )
        )
        if dup:
            raise ProcuraError(
                "DUPLICATE_INVOICE",
                f"Invoice '{data.invoice_number}' has already been captured for this supplier",
                status_code=409,
            )

        # 2. Validate supplier, PO, and beneficiary
        sup = db.scalar(select(Supplier).where(Supplier.id == data.supplier_id, Supplier.organisation_id == organisation_id))
        if not sup:
            raise ProcuraError("SUPPLIER_NOT_FOUND", "Supplier not found", status_code=404)
        po = db.scalar(
            select(PurchaseOrder).where(
                PurchaseOrder.id == data.purchase_order_id, PurchaseOrder.organisation_id == organisation_id
            )
        )
        if not po:
            raise ProcuraError("PO_NOT_FOUND", "Purchase Order not found", status_code=404)
        if po.supplier_id != sup.id:
            raise ProcuraError("SUPPLIER_MISMATCH", "Invoice supplier does not match PO supplier", status_code=400)

        ben = db.scalar(
            select(SupplierBeneficiary).where(
                SupplierBeneficiary.id == data.beneficiary_id,
                SupplierBeneficiary.supplier_id == sup.id,
                SupplierBeneficiary.organisation_id == organisation_id,
            )
        )
        if not ben:
            raise ProcuraError("BENEFICIARY_NOT_FOUND", "Beneficiary account not found for supplier", status_code=404)
        if ben.verification_status != "verified":
            raise ProcuraError(
                "BENEFICIARY_UNVERIFIED",
                "Supplier beneficiary bank/wallet account is not verified",
                status_code=403,
            )

        # 3. Document extraction validation (if raw_document provided, run through swappable extractor)
        injection_flags: list[str] = []
        extraction_provider = "structured_api"
        extracted_payload = data.raw_document or {}
        if data.raw_document:
            extracted = get_document_extractor().extract_invoice(data.raw_document)
            extraction_provider = extracted.provider_name
            injection_flags = extracted.injection_flags
            extracted_payload = extracted.model_dump()

        # 4. Three-way match: PO vs Goods Receipt vs Invoice
        received_qty = db.scalar(
            select(func.coalesce(func.sum(GoodsReceipt.quantity_received), 0)).where(
                GoodsReceipt.purchase_order_id == po.id,
                GoodsReceipt.quality_accepted.is_(True),
            )
        ) or 0

        discrepancies: list[str] = []
        if data.raw_document and data.raw_document.get("po_number") and str(data.raw_document["po_number"]) != po.po_number:
            discrepancies.append(f"wrong_po_reference:{data.raw_document['po_number']}!={po.po_number}")
        if abs((Decimal(data.quantity_invoiced) * data.unit_price) - data.subtotal_amount) > Decimal("0.01"):
            discrepancies.append("subtotal_math_error")
        if abs((data.subtotal_amount + data.tax_amount + data.shipping_amount) - data.total_amount) > Decimal("0.01"):
            discrepancies.append("total_math_or_tax_error")
        if data.currency.upper() != po.currency:
            discrepancies.append(f"currency_mismatch:{data.currency}!={po.currency}")
        if data.quantity_invoiced > int(received_qty):
            discrepancies.append(f"qty_invoiced({data.quantity_invoiced})>qty_received({received_qty})")
        if abs(data.unit_price - po.unit_price) / po.unit_price > MATCH_TOLERANCE:
            discrepancies.append("unit_price_variance_exceeds_tolerance")
        expected_total = (po.total_amount * Decimal(data.quantity_invoiced)) / Decimal(po.quantity)
        if expected_total > 0 and abs(data.total_amount - expected_total) / expected_total > MATCH_TOLERANCE:
            discrepancies.append(f"total_variance:billed={data.total_amount},expected={expected_total:.2f}")
        if injection_flags:
            discrepancies.append("prompt_injection_detected_in_document")

        match_status = "matched" if not discrepancies else "discrepancy"
        inv_status = "matched" if not discrepancies else "blocked"

        inv = Invoice(
            organisation_id=organisation_id,
            invoice_number=data.invoice_number,
            supplier_id=sup.id,
            purchase_order_id=po.id,
            beneficiary_id=ben.id,
            quantity_invoiced=data.quantity_invoiced,
            unit_price=data.unit_price,
            subtotal_amount=data.subtotal_amount,
            tax_amount=data.tax_amount,
            total_amount=data.total_amount,
            currency=data.currency.upper(),
            extraction_provider=extraction_provider,
            extracted_payload=extracted_payload,
            validated_by_human_or_rule=True,
            three_way_match_status=match_status,
            match_details={
                "received_qty": int(received_qty),
                "po_qty": po.quantity,
                "discrepancies": discrepancies,
                "injection_flags": injection_flags,
            },
            status=inv_status,
        )
        db.add(inv)
        db.flush()
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type=actor_type,
            actor_id=str(actor_id),
            event_type="invoice_three_way_matched" if match_status == "matched" else "invoice_discrepancy_flagged",
            resource_type="invoice",
            resource_id=str(inv.id),
            payload={
                "invoice_number": inv.invoice_number,
                "three_way_match_status": match_status,
                "discrepancies": discrepancies,
            },
        )
        db.commit()
        db.refresh(inv)
        return inv

    @staticmethod
    def approve_exception(
        db: Session, *, organisation_id: uuid.UUID, approver_id: uuid.UUID, invoice_id: uuid.UUID, comment: str
    ) -> Invoice:
        inv = db.scalar(select(Invoice).where(Invoice.id == invoice_id, Invoice.organisation_id == organisation_id))
        if not inv:
            raise ProcuraError("INVOICE_NOT_FOUND", "Invoice not found", status_code=404)
        if inv.three_way_match_status != "discrepancy":
            raise ProcuraError("NO_EXCEPTION_PENDING", "Invoice does not have a pending discrepancy", status_code=400)
        inv.three_way_match_status = "exception_approved"
        inv.status = "matched"
        inv.match_details = {**inv.match_details, "exception_approved_by": str(approver_id), "exception_comment": comment}
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="human",
            actor_id=str(approver_id),
            event_type="invoice_exception_approved",
            resource_type="invoice",
            resource_id=str(inv.id),
            payload={"comment": comment},
        )
        db.commit()
        db.refresh(inv)
        return inv
