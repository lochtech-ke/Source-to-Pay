"""
Procura Development Demonstration Seed Script (Kenya Enterprise Scenario).

IMPORTANT: All entities, credentials, and transactions created by this script are
DEMONSTRATION DATA ONLY. Never reuse demo credentials or seed data in production.
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import uuid
from decimal import Decimal

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import backend.models  # noqa: F401
from backend.core.config import get_settings
from backend.database.base import Base
from backend.database.session import SessionLocal, build_engine
from backend.models.identity import Department, Organisation
from backend.models.authority import Policy
from backend.schemas.authority import MandateCreate, MandateLimitsIn
from backend.schemas.finance import InvoiceCreate, TransactionCreateRequest
from backend.schemas.procurement import (
    GoodsReceiptCreate,
    QuotationCreate,
    RequisitionCreate,
    RFQCreate,
    SupplierBeneficiaryCreate,
    SupplierCreate,
)
from backend.services.authority_service import ApprovalService, ConsentService, MandateService
from backend.services.identity_service import IdentityService
from backend.services.invoice_service import InvoiceService
from backend.services.payment_service import PaymentService
from backend.services.procurement_service import ProcurementService


def seed_demo_data() -> None:
    settings = get_settings()
    if settings.procura_env == "production":
        raise RuntimeError("Refusing to run demo seed script in production environment")

    engine = build_engine()
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        from sqlalchemy import select

        existing = db.scalar(select(Organisation).where(Organisation.slug == "savannah-demo-ke"))
        if existing:
            print("[DEMO] Seed data already present for 'savannah-demo-ke'.")
            return

        org, admin = IdentityService.bootstrap_organisation(
            db,
            name="Savannah Industrial Kenya Ltd [DEMO]",
            slug="savannah-demo-ke",
            registration_number="PVT-DEMO-2026-KE",
            country_code="KE",
            base_currency="KES",
            supported_currencies=["KES", "USD"],
            admin_email="admin@savannah-demo.co.ke",
            admin_full_name="Amina Mwangi (Demo Admin)",
            admin_password="DemoAdminPass!2026",
        )
        org.settings = {**org.settings, "demo": True}
        db.commit()

        # 3 Departments
        depts = []
        for code, name, cc, budget in [
            ("OPS", "Nairobi Operations", "CC-OPS-100", Decimal("5000000.00")),
            ("IT", "Enterprise IT", "CC-IT-200", Decimal("3500000.00")),
            ("FIN", "Corporate Finance", "CC-FIN-300", Decimal("2000000.00")),
        ]:
            d = Department(
                organisation_id=org.id,
                code=code,
                name=name,
                cost_center=cc,
                budget_allocated=budget,
                budget_currency="KES",
            )
            db.add(d)
            depts.append(d)
        db.commit()
        for d in depts:
            db.refresh(d)

        # Users: Procurement Manager & Finance Approver
        proc_mgr, _ = IdentityService.create_user(
            db,
            organisation_id=org.id,
            actor_id=admin.id,
            email="procurement@savannah-demo.co.ke",
            full_name="David Kamau (Demo Procurement Manager)",
            password="DemoProcPass!2026",
            department_id=depts[0].id,
            role_names=["procurement_manager"],
        )
        fin_app, _ = IdentityService.create_user(
            db,
            organisation_id=org.id,
            actor_id=admin.id,
            email="finance@savannah-demo.co.ke",
            full_name="Grace Ochieng (Demo Finance Approver)",
            password="DemoFinPass!2026",
            department_id=depts[2].id,
            role_names=["finance_approver"],
        )

        # 4 Agents
        proc_agent, _, _ = IdentityService.register_agent(
            db,
            organisation_id=org.id,
            actor_id=admin.id,
            agent_code="PROC-DEMO-01",
            name="Procurement Intake & Triage Agent [DEMO]",
            classification="procurement",
            autonomy_level="L2",
            capabilities=["requisitions:read", "requisitions:write"],
        )
        src_agent, _, _ = IdentityService.register_agent(
            db,
            organisation_id=org.id,
            actor_id=admin.id,
            agent_code="SRC-DEMO-01",
            name="Supplier Sourcing Agent [DEMO]",
            classification="sourcing",
            autonomy_level="L2",
            capabilities=["rfqs:read", "rfqs:write", "suppliers:read"],
        )
        inv_agent, _, _ = IdentityService.register_agent(
            db,
            organisation_id=org.id,
            actor_id=admin.id,
            agent_code="INV-DEMO-01",
            name="Invoice Extraction & Matching Agent [DEMO]",
            classification="invoice",
            autonomy_level="L1",
            capabilities=["invoices:read", "invoices:write"],
        )
        pay_agent, _, _ = IdentityService.register_agent(
            db,
            organisation_id=org.id,
            actor_id=admin.id,
            agent_code="PAY-DEMO-01",
            name="Payment & Reconciliation Agent [DEMO]",
            classification="payment_reconciliation",
            autonomy_level="L2",
            capabilities=["transactions:read", "transactions:write", "reconciliation:write"],
        )

        # Policy & Consent & Mandate
        db.add(
            Policy(
                organisation_id=org.id,
                policy_code="KE_CORP_S2P_V1",
                name="Kenya Corporate Source-to-Pay Policy v1 [DEMO]",
                version=1,
                engine_type="deterministic",
                rules={"blocked_categories": ["gift_cards", "cash_equivalents", "personal"], "match_tolerance": "0.02"},
                is_active=True,
                created_by=admin.id,
            )
        )
        db.commit()

        ConsentService.grant(
            db,
            organisation_id=org.id,
            principal_user_id=admin.id,
            purpose="initiate_payments",
            terms_version="1.0",
            constraints={"demo": True},
            ttl_days=365,
        )

        mandate = MandateService.issue_mandate(
            db,
            organisation_id=org.id,
            issuer_user_id=admin.id,
            data=MandateCreate(
                agent_id=pay_agent.id,
                mandate_reference="MND-DEMO-KE-01",
                permitted_categories=["office_supplies", "it_equipment"],
                permitted_tx_types=["invoice_payment"],
                permitted_currencies=["KES", "USD"],
                permitted_rails=["local_sandbox"],
                permitted_countries=["KE"],
                limits=MandateLimitsIn(
                    currency="KES",
                    max_per_transaction=Decimal("500000.00"),
                    daily_limit=Decimal("1000000.00"),
                    monthly_limit=Decimal("3000000.00"),
                    aggregate_exposure_limit=Decimal("5000000.00"),
                    step_up_threshold=Decimal("250000.00"),
                    max_tx_per_day=20,
                ),
            ),
        )

        # 3 Suppliers + verified sandbox beneficiary
        sup1 = ProcurementService.create_supplier(
            db,
            organisation_id=org.id,
            actor_id=admin.id,
            data=SupplierCreate(
                supplier_code="SUP-NBO-001",
                legal_name="Nairobi Office Supplies Ltd [DEMO]",
                tax_pin="P051000111A",
                country_code="KE",
                categories=["office_supplies"],
            ),
        )
        sup2 = ProcurementService.create_supplier(
            db,
            organisation_id=org.id,
            actor_id=admin.id,
            data=SupplierCreate(
                supplier_code="SUP-ELD-002",
                legal_name="Rift Stationery & Print [DEMO]",
                tax_pin="P051000222B",
                country_code="KE",
                categories=["office_supplies"],
            ),
        )
        sup3 = ProcurementService.create_supplier(
            db,
            organisation_id=org.id,
            actor_id=admin.id,
            data=SupplierCreate(
                supplier_code="SUP-KSM-003",
                legal_name="Lake Basin Tech Hardware [DEMO]",
                tax_pin="P051000333C",
                country_code="KE",
                categories=["it_equipment"],
            ),
        )
        ben1 = ProcurementService.add_beneficiary(
            db,
            organisation_id=org.id,
            actor_id=admin.id,
            supplier_id=sup1.id,
            data=SupplierBeneficiaryCreate(
                rail_type="local_sandbox",
                account_label="KCB Sandbox Account [DEMO]",
                account_number="1100998877",
                bank_or_paybill_code="KCBKE",
                currency="KES",
                bank_country="KE",
            ),
            auto_verify=True,
        )

        # Sample completed S2P flow + sample pending requisition
        req1, _ = ProcurementService.create_requisition(
            db,
            organisation_id=org.id,
            actor_type="agent",
            actor_id=proc_agent.id,
            data=RequisitionCreate(
                department_id=depts[0].id,
                requester_id=proc_mgr.id,
                raw_prompt="Procure 100 reams of A4 paper and printer toner for KES 116000",
            ),
        )
        rfq1 = ProcurementService.create_rfq(
            db,
            organisation_id=org.id,
            actor_type="agent",
            actor_id=src_agent.id,
            data=RFQCreate(requisition_id=req1.id, supplier_ids=[sup1.id, sup2.id]),
        )
        ProcurementService.add_quotation_and_score(
            db,
            organisation_id=org.id,
            actor_type="agent",
            actor_id=src_agent.id,
            rfq_id=rfq1.id,
            data=QuotationCreate(
                supplier_id=sup2.id,
                unit_price=Decimal("1100.00"),
                tax_amount=Decimal("17600.00"),
                lead_time_days=7,
            ),
        )
        quots = ProcurementService.add_quotation_and_score(
            db,
            organisation_id=org.id,
            actor_type="agent",
            actor_id=src_agent.id,
            rfq_id=rfq1.id,
            data=QuotationCreate(
                supplier_id=sup1.id,
                unit_price=Decimal("1000.00"),
                tax_amount=Decimal("16000.00"),
                lead_time_days=3,
            ),
        )
        best_q = next(q for q in quots if q.is_recommended)
        ap = ProcurementService.request_requisition_approval(
            db, organisation_id=org.id, actor_id=proc_agent.id, requisition_id=req1.id
        )
        ApprovalService.decide(
            db,
            organisation_id=org.id,
            approval_id=ap.id,
            approver_user_id=fin_app.id,
            approver_roles=["finance_approver"],
            approved=True,
            comment="Demo approved",
        )
        po1 = ProcurementService.create_purchase_order(
            db,
            organisation_id=org.id,
            actor_type="agent",
            actor_id=proc_agent.id,
            requisition_id=req1.id,
            quotation_id=best_q.id,
        )
        ProcurementService.record_goods_receipt(
            db,
            organisation_id=org.id,
            receiver_user_id=proc_mgr.id,
            data=GoodsReceiptCreate(purchase_order_id=po1.id, quantity_received=100, quality_accepted=True),
        )
        inv1 = InvoiceService.capture_and_match(
            db,
            organisation_id=org.id,
            actor_type="agent",
            actor_id=inv_agent.id,
            data=InvoiceCreate(
                supplier_id=sup1.id,
                purchase_order_id=po1.id,
                beneficiary_id=ben1.id,
                invoice_number="INV-DEMO-2026-001",
                quantity_invoiced=100,
                unit_price=Decimal("1000.00"),
                subtotal_amount=Decimal("100000.00"),
                tax_amount=Decimal("16000.00"),
                total_amount=Decimal("116000.00"),
                currency="KES",
            ),
        )
        tx1 = PaymentService.create_and_authorise_transaction(
            db,
            organisation_id=org.id,
            actor_type="agent",
            actor_id=pay_agent.id,
            data=TransactionCreateRequest(
                invoice_id=inv1.id,
                agent_id=pay_agent.id,
                mandate_id=mandate.id,
                rail_type="local_sandbox",
                idempotency_key="demo-seed-tx-001",
            ),
        )
        PaymentService.execute_transaction(
            db,
            organisation_id=org.id,
            actor_type="agent",
            actor_id=pay_agent.id,
            transaction_id=tx1.id,
            simulate_outcome="settled",
        )
        PaymentService.reconcile_transaction(
            db,
            organisation_id=org.id,
            actor_type="agent",
            actor_id=pay_agent.id,
            transaction_id=tx1.id,
        )

        # Second open requisition for live demo workflow
        ProcurementService.create_requisition(
            db,
            organisation_id=org.id,
            actor_type="agent",
            actor_id=proc_agent.id,
            data=RequisitionCreate(
                department_id=depts[1].id,
                requester_id=proc_mgr.id,
                raw_prompt="Procure 5 enterprise laptops for engineering for KES 450000",
            ),
        )
        print("[DEMO] Seeded Savannah Industrial Kenya Ltd ('savannah-demo-ke') successfully.")
        print("       Demo Admin: admin@savannah-demo.co.ke / DemoAdminPass!2026")
        print("       Demo Finance Approver: finance@savannah-demo.co.ke / DemoFinPass!2026")


if __name__ == "__main__":
    seed_demo_data()
