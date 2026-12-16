from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.audit.service import AuditService
from backend.core.errors import ProcuraError
from backend.core.security import get_signer, sha256_hex, utcnow
from backend.models.authority import Approval, Mandate
from backend.models.finance import (
    Dispute,
    Invoice,
    PaymentAttempt,
    ReconciliationRecord,
    Transaction,
)
from backend.models.identity import Agent, AgentCredential, Organisation
from backend.models.procurement import (
    PurchaseOrder,
    Requisition,
    Supplier,
    SupplierBeneficiary,
)
from backend.payments.adapter import get_payment_adapter
from backend.payments.state_machine import TransactionState, transition_state
from backend.policies.engine import PolicyEngine, PolicyEvaluationInput
from backend.schemas.finance import DisputeCreate, DisputeResolveRequest, TransactionCreateRequest
from backend.services.authority_service import (
    ApprovalService,
    ConsentService,
    LimitAndExposureService,
    MandateService,
)
from backend.services.risk_service import RiskService
from backend.workflows.engine import DurableWorkflowEngine


class PaymentService:
    @staticmethod
    def create_and_authorise_transaction(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        actor_type: str,
        actor_id: uuid.UUID,
        data: TransactionCreateRequest,
    ) -> Transaction:
        # 1. Idempotency check
        existing = db.scalar(
            select(Transaction).where(
                Transaction.organisation_id == organisation_id,
                Transaction.idempotency_key == data.idempotency_key,
            )
        )
        if existing:
            return existing

        # 2. Load & validate core objects
        org = db.scalar(select(Organisation).where(Organisation.id == organisation_id))
        inv = db.scalar(select(Invoice).where(Invoice.id == data.invoice_id, Invoice.organisation_id == organisation_id))
        if not org or not inv:
            raise ProcuraError("INVOICE_NOT_FOUND", "Invoice not found", status_code=404)
        if inv.status == "paid":
            raise ProcuraError("INVOICE_ALREADY_PAID", "Invoice has already been paid", status_code=409)
        if inv.three_way_match_status not in ("matched", "exception_approved"):
            raise ProcuraError("INVOICE_NOT_MATCHED", "Invoice must pass 3-way match before payment", status_code=403)

        po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.id == inv.purchase_order_id))
        req = db.scalar(select(Requisition).where(Requisition.id == po.requisition_id)) if po else None
        sup = db.scalar(select(Supplier).where(Supplier.id == inv.supplier_id))
        ben = db.scalar(select(SupplierBeneficiary).where(SupplierBeneficiary.id == inv.beneficiary_id))
        agent = db.scalar(select(Agent).where(Agent.id == data.agent_id, Agent.organisation_id == organisation_id))
        if not po or not req or not sup or not ben or not agent:
            raise ProcuraError("OBLIGATION_MISSING", "PO, requisition, supplier, beneficiary, or agent missing", status_code=404)

        if agent.status != "active":
            raise ProcuraError("AGENT_INACTIVE", f"Agent is {agent.status}", status_code=403)
        cred = db.scalar(
            select(AgentCredential).where(AgentCredential.agent_id == agent.id, AgentCredential.status == "active")
        )
        if not cred:
            raise ProcuraError("CREDENTIAL_INACTIVE", "Agent has no active credential", status_code=403)

        # 3. Verify Mandate, Scope, Consent
        mandate = MandateService.verify_mandate(
            db,
            organisation_id=organisation_id,
            mandate_id=data.mandate_id,
            agent_id=agent.id,
            category=req.category_name,
            tx_type="invoice_payment",
            supplier_id=sup.id,
            currency=inv.currency,
            rail=data.rail_type,
            country=ben.bank_country,
            amount=inv.total_amount,
        )
        ConsentService.verify_active(db, organisation_id=organisation_id, purpose="initiate_payments")

        # 4. Create transaction in CREATED -> VALIDATING
        tx_ref = f"TXN-{uuid.uuid4().hex[:10].upper()}"
        tx = Transaction(
            organisation_id=organisation_id,
            transaction_reference=tx_ref,
            idempotency_key=data.idempotency_key,
            purchase_order_id=po.id,
            invoice_id=inv.id,
            supplier_id=sup.id,
            beneficiary_id=ben.id,
            agent_id=agent.id,
            mandate_id=mandate.id,
            mandate_version=mandate.version,
            amount=inv.total_amount,
            currency=inv.currency,
            rail_type=data.rail_type,
            state=TransactionState.CREATED.value,
        )
        db.add(tx)
        db.flush()

        tx.state = transition_state(tx.state, TransactionState.VALIDATING)

        # 5. Risk evaluation
        risk = RiskService.evaluate_transaction_risk(
            db,
            organisation_id=organisation_id,
            supplier=sup,
            beneficiary=ben,
            mandate_id=mandate.id,
            amount=inv.total_amount,
            injection_flags=inv.match_details.get("injection_flags", []),
            transaction_id=tx.id,
        )

        # 6. Check if human payment approval is required by mandate or risk
        lim_step_up = mandate.limits.step_up_threshold if mandate.limits else inv.total_amount
        needs_human_tx_approval = (
            inv.total_amount > lim_step_up
            or risk.outcome == "step_up"
            or bool(mandate.approval_rules.get("require_payment_approval", False))
        )

        # 7. Independent Policy Decision
        policy_decision = PolicyEngine.evaluate(
            db,
            PolicyEvaluationInput(
                organisation_id=organisation_id,
                tenant_status=org.status,
                agent_id=agent.id,
                agent_status=agent.status,
                credential_active=True,
                mandate_id=mandate.id,
                mandate_version=mandate.version,
                mandate_status=mandate.status,
                mandate_in_window=True,
                mandate_scope_ok=True,
                within_spending_limits=True,
                category=req.category_name,
                supplier_kyb_verified=(sup.kyb_status == "verified"),
                supplier_sanctions_clear=(sup.sanctions_status == "clear"),
                beneficiary_verified=(ben.verification_status == "verified"),
                budget_sufficient=True,
                approval_satisfied=not needs_human_tx_approval,
                risk_outcome=risk.outcome,
                rail_permitted=(data.rail_type in mandate.permitted_rails),
                country_and_currency_ok=True,
                three_way_matched=True,
                amount=inv.total_amount,
                subject_type="transaction",
                subject_id=str(tx.id),
                transaction_reference=tx.transaction_reference,
                evidence_refs=[str(inv.id), str(po.id), str(mandate.id)],
            ),
        )
        tx.policy_decision_id = policy_decision.id

        if policy_decision.outcome == "DENY":
            tx.state = transition_state(tx.state, TransactionState.REJECTED)
            tx.failure_reason = ", ".join(policy_decision.reason_codes)
            db.commit()
            db.refresh(tx)
            return tx

        if policy_decision.outcome == "HOLD_FOR_INVESTIGATION":
            tx.state = transition_state(tx.state, TransactionState.UNDER_INVESTIGATION)
            tx.failure_reason = ", ".join(policy_decision.reason_codes)
            db.commit()
            db.refresh(tx)
            return tx

        if policy_decision.outcome in ("REQUIRE_HUMAN_APPROVAL", "REQUIRE_ADDITIONAL_VERIFICATION"):
            tx.state = transition_state(tx.state, TransactionState.PENDING_APPROVAL)
            db.commit()
            ApprovalService.request_approval(
                db,
                organisation_id=organisation_id,
                subject_type="transaction",
                subject_id=tx.id,
                required_role="finance_approver",
                requester_user_id=req.requester_id,
                requested_by_actor=str(actor_id),
                challenge_digest=sha256_hex(
                    {
                        "transaction_reference": tx.transaction_reference,
                        "amount": str(tx.amount),
                        "currency": tx.currency,
                        "beneficiary_hash": ben.account_hash,
                    }
                ),
            )
            db.refresh(tx)
            return tx

        # 8. Authorised -> Reserve Exposure -> Sign Instruction -> Ready
        return PaymentService._authorise_reserve_and_sign(
            db, tx=tx, mandate=mandate, req=req, ben=ben, actor_type=actor_type, actor_id=actor_id
        )

    @staticmethod
    def _authorise_reserve_and_sign(
        db: Session,
        *,
        tx: Transaction,
        mandate: Mandate,
        req: Requisition,
        ben: SupplierBeneficiary,
        actor_type: str,
        actor_id: uuid.UUID,
    ) -> Transaction:
        tx.state = transition_state(tx.state, TransactionState.AUTHORISED)
        reservation = LimitAndExposureService.reserve_exposure(
            db,
            organisation_id=tx.organisation_id,
            mandate_id=mandate.id,
            department_id=req.department_id,
            amount=tx.amount,
            currency=tx.currency,
            requisition_id=req.id,
            transaction_id=tx.id,
        )
        tx.reservation_id = reservation.id
        tx.state = transition_state(tx.state, TransactionState.RESERVED)

        instruction = {
            "transaction_reference": tx.transaction_reference,
            "idempotency_key": tx.idempotency_key,
            "organisation_id": str(tx.organisation_id),
            "agent_id": str(tx.agent_id),
            "mandate_id": str(mandate.id),
            "mandate_version": mandate.version,
            "beneficiary_account_hash": ben.account_hash,
            "amount": str(tx.amount),
            "currency": tx.currency,
            "rail_type": tx.rail_type,
        }
        signer = get_signer()
        priv_pem, _pub_pem = signer.generate_keypair_pem()
        tx.signed_instruction = instruction
        tx.signature = signer.sign_canonical(priv_pem, instruction)
        tx.state = transition_state(tx.state, TransactionState.READY_FOR_EXECUTION)
        tx.version += 1

        AuditService.record(
            db,
            organisation_id=tx.organisation_id,
            actor_type=actor_type,
            actor_id=str(actor_id),
            event_type="transaction_authorised_and_signed",
            resource_type="transaction",
            resource_id=str(tx.id),
            mandate_version=mandate.version,
            transaction_reference=tx.transaction_reference,
            payload={"amount": str(tx.amount), "currency": tx.currency, "reservation_id": str(reservation.id)},
        )
        db.commit()
        db.refresh(tx)
        return tx

    @staticmethod
    def approve_pending_transaction(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        transaction_id: uuid.UUID,
        approver_id: uuid.UUID,
        approver_roles: list[str],
        approved: bool,
        comment: str | None = None,
    ) -> Transaction:
        tx = db.scalar(
            select(Transaction).where(Transaction.id == transaction_id, Transaction.organisation_id == organisation_id)
        )
        if not tx:
            raise ProcuraError("TRANSACTION_NOT_FOUND", "Transaction not found", status_code=404)
        if tx.state != TransactionState.PENDING_APPROVAL.value:
            raise ProcuraError("NO_APPROVAL_PENDING", "Transaction is not pending approval", status_code=409)

        approval = db.scalar(
            select(Approval)
            .where(
                Approval.organisation_id == organisation_id,
                Approval.subject_type == "transaction",
                Approval.subject_id == tx.id,
                Approval.decision == "pending",
            )
            .limit(1)
        )
        if not approval:
            raise ProcuraError("APPROVAL_NOT_FOUND", "Pending approval record missing", status_code=404)

        ApprovalService.decide(
            db,
            organisation_id=organisation_id,
            approval_id=approval.id,
            approver_user_id=approver_id,
            approver_roles=approver_roles,
            approved=approved,
            comment=comment,
        )
        if not approved:
            tx.state = transition_state(tx.state, TransactionState.REJECTED)
            tx.failure_reason = f"Rejected by approver: {comment or 'no comment'}"
            db.commit()
            db.refresh(tx)
            return tx

        mandate = MandateService.verify_mandate(
            db, organisation_id=organisation_id, mandate_id=tx.mandate_id, agent_id=tx.agent_id
        )
        po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.id == tx.purchase_order_id))
        req = db.scalar(select(Requisition).where(Requisition.id == po.requisition_id))
        ben = db.scalar(select(SupplierBeneficiary).where(SupplierBeneficiary.id == tx.beneficiary_id))
        return PaymentService._authorise_reserve_and_sign(
            db, tx=tx, mandate=mandate, req=req, ben=ben, actor_type="human", actor_id=approver_id
        )

    @staticmethod
    def execute_transaction(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        actor_type: str,
        actor_id: uuid.UUID,
        transaction_id: uuid.UUID,
        simulate_outcome: str = "settled",
    ) -> Transaction:
        tx = db.scalar(
            select(Transaction).where(Transaction.id == transaction_id, Transaction.organisation_id == organisation_id)
        )
        if not tx:
            raise ProcuraError("TRANSACTION_NOT_FOUND", "Transaction not found", status_code=404)

        # Idempotent replay protection if already settled or submitted
        if tx.state == TransactionState.SETTLED.value:
            return tx
        if tx.state == TransactionState.UNDER_INVESTIGATION.value:
            raise ProcuraError(
                "TRANSACTION_UNDER_INVESTIGATION",
                "Uncertain payment outcome; inquire provider status rather than blind retrying",
                status_code=409,
            )
        if tx.state != TransactionState.READY_FOR_EXECUTION.value:
            raise ProcuraError(
                "TRANSACTION_NOT_READY",
                f"Transaction in state '{tx.state}' cannot be executed",
                status_code=409,
            )

        # Re-verify mandate & agent IMMEDIATELY before execution (revoked authority respected at execution time!)
        agent = db.scalar(select(Agent).where(Agent.id == tx.agent_id))
        if not agent or agent.status != "active":
            raise ProcuraError("AGENT_INACTIVE", "Agent inactive at execution boundary", status_code=403)
        MandateService.verify_mandate(
            db,
            organisation_id=organisation_id,
            mandate_id=tx.mandate_id,
            agent_id=tx.agent_id,
            amount=tx.amount,
        )

        tx.state = transition_state(tx.state, TransactionState.SUBMITTED)
        db.flush()

        adapter = get_payment_adapter(tx.rail_type)
        ben = db.scalar(select(SupplierBeneficiary).where(SupplierBeneficiary.id == tx.beneficiary_id))
        assert ben is not None

        res = adapter.initiate_payment(
            idempotency_key=tx.idempotency_key,
            transaction_reference=tx.transaction_reference,
            amount=tx.amount,
            currency=tx.currency,
            beneficiary_account_hash=ben.account_hash,
            simulate_outcome=simulate_outcome,
        )

        attempt = PaymentAttempt(
            organisation_id=organisation_id,
            transaction_id=tx.id,
            attempt_number=1,
            adapter_name=res.adapter_name,
            is_sandbox=res.is_sandbox,
            idempotency_key=tx.idempotency_key,
            request_payload_hash=sha256_hex(tx.signed_instruction),
            provider_reference=res.provider_reference,
            status=res.status,
            error_code=res.error_code,
            error_message=res.error_message,
            completed_at=utcnow() if res.status in ("settled", "failed") else None,
        )
        db.add(attempt)
        tx.provider_reference = res.provider_reference

        if res.status == "settled":
            tx.state = transition_state(tx.state, TransactionState.SETTLED)
            if tx.reservation_id:
                LimitAndExposureService.commit_reservation(db, tx.reservation_id)
            inv = db.scalar(select(Invoice).where(Invoice.id == tx.invoice_id))
            if inv:
                inv.status = "paid"
        elif res.status == "failed":
            tx.state = transition_state(tx.state, TransactionState.FAILED)
            tx.failure_reason = res.error_message or res.error_code
            if tx.reservation_id:
                LimitAndExposureService.release_reservation(db, tx.reservation_id)
        else:
            # Uncertain timeout: hold under investigation and RETAIN exposure reservation
            tx.state = transition_state(tx.state, TransactionState.UNDER_INVESTIGATION)
            tx.failure_reason = res.error_message or "Uncertain provider response"

        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type=actor_type,
            actor_id=str(actor_id),
            event_type=f"payment_{res.status}",
            resource_type="transaction",
            resource_id=str(tx.id),
            mandate_version=tx.mandate_version,
            transaction_reference=tx.transaction_reference,
            payload={
                "adapter": res.adapter_name,
                "is_sandbox": res.is_sandbox,
                "provider_reference": res.provider_reference,
                "state": tx.state,
            },
        )
        db.commit()
        db.refresh(tx)
        return tx

    @staticmethod
    def inquire_and_recover(
        db: Session, *, organisation_id: uuid.UUID, actor_type: str, actor_id: uuid.UUID, transaction_id: uuid.UUID
    ) -> Transaction:
        tx = db.scalar(
            select(Transaction).where(Transaction.id == transaction_id, Transaction.organisation_id == organisation_id)
        )
        if not tx:
            raise ProcuraError("TRANSACTION_NOT_FOUND", "Transaction not found", status_code=404)
        adapter = get_payment_adapter(tx.rail_type)
        res = adapter.inquire_status(provider_reference=tx.provider_reference, idempotency_key=tx.idempotency_key)
        if res.status == "settled" and tx.state in (
            TransactionState.UNDER_INVESTIGATION.value,
            TransactionState.PROCESSING.value,
            TransactionState.SUBMITTED.value,
        ):
            tx.state = transition_state(tx.state, TransactionState.SETTLED)
            tx.failure_reason = None
            if tx.reservation_id:
                LimitAndExposureService.commit_reservation(db, tx.reservation_id)
            inv = db.scalar(select(Invoice).where(Invoice.id == tx.invoice_id))
            if inv:
                inv.status = "paid"
            AuditService.record(
                db,
                organisation_id=organisation_id,
                actor_type=actor_type,
                actor_id=str(actor_id),
                event_type="payment_recovered_settled",
                resource_type="transaction",
                resource_id=str(tx.id),
                transaction_reference=tx.transaction_reference,
                payload={"provider_reference": res.provider_reference},
            )
            db.commit()
            db.refresh(tx)
        return tx

    @staticmethod
    def reconcile_transaction(
        db: Session, *, organisation_id: uuid.UUID, actor_type: str, actor_id: uuid.UUID, transaction_id: uuid.UUID
    ) -> ReconciliationRecord:
        tx = db.scalar(
            select(Transaction).where(Transaction.id == transaction_id, Transaction.organisation_id == organisation_id)
        )
        if not tx:
            raise ProcuraError("TRANSACTION_NOT_FOUND", "Transaction not found", status_code=404)
        if tx.state != TransactionState.SETTLED.value:
            raise ProcuraError("NOT_SETTLED", "Only SETTLED transactions can be reconciled", status_code=409)

        existing = db.scalar(select(ReconciliationRecord).where(ReconciliationRecord.transaction_id == tx.id))
        if existing:
            return existing

        po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.id == tx.purchase_order_id))
        inv = db.scalar(select(Invoice).where(Invoice.id == tx.invoice_id))
        assert po is not None and inv is not None

        settled_amt = tx.amount
        variance = inv.total_amount - settled_amt
        journals = [
            {"account": "DR Expense / Inventory", "amount": str(inv.total_amount), "currency": tx.currency},
            {"account": "CR Accounts Payable", "amount": str(inv.total_amount), "currency": tx.currency},
            {"account": "DR Accounts Payable", "amount": str(settled_amt), "currency": tx.currency},
            {"account": f"CR Cash ({tx.rail_type})", "amount": str(settled_amt), "currency": tx.currency},
        ]
        rec = ReconciliationRecord(
            organisation_id=organisation_id,
            transaction_id=tx.id,
            invoice_id=inv.id,
            purchase_order_id=po.id,
            provider_reference=tx.provider_reference or tx.transaction_reference,
            expected_amount=inv.total_amount,
            settled_amount=settled_amt,
            variance_amount=variance,
            currency=tx.currency,
            status="matched" if variance == Decimal("0.00") else "variance",
            journal_entries=journals,
            reconciled_by=str(actor_id),
        )
        po.status = "closed"
        db.add(rec)
        db.flush()

        wf = DurableWorkflowEngine.start_or_get(db, organisation_id=organisation_id, business_key=str(po.requisition_id))
        DurableWorkflowEngine.record_step(
            db,
            wf=wf,
            step_name="RECONCILIATION",
            status="completed",
            idempotency_key=tx.transaction_reference,
            output_summary={"reconciliation_id": str(rec.id), "status": rec.status},
        )
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type=actor_type,
            actor_id=str(actor_id),
            event_type="transaction_reconciled",
            resource_type="reconciliation",
            resource_id=str(rec.id),
            transaction_reference=tx.transaction_reference,
            payload={"status": rec.status, "settled_amount": str(settled_amt)},
        )
        db.commit()
        db.refresh(rec)
        return rec

    @staticmethod
    def open_dispute(
        db: Session, *, organisation_id: uuid.UUID, actor_id: uuid.UUID, data: DisputeCreate
    ) -> Dispute:
        tx = db.scalar(
            select(Transaction).where(Transaction.id == data.transaction_id, Transaction.organisation_id == organisation_id)
        )
        if not tx:
            raise ProcuraError("TRANSACTION_NOT_FOUND", "Transaction not found", status_code=404)
        proposed = {
            "rule": "PROVISIONAL_POLICY_ASSESSMENT",
            "requires_human_arbiter": True,
            "dispute_type": data.dispute_type,
        }
        disp = Dispute(
            organisation_id=organisation_id,
            dispute_reference=f"DSP-{uuid.uuid4().hex[:8].upper()}",
            transaction_id=tx.id,
            dispute_type=data.dispute_type,
            claimed_amount=data.claimed_amount,
            currency=tx.currency,
            description=data.description,
            proposed_liability=proposed,
            status="assessed",
        )
        db.add(disp)
        db.flush()
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="human",
            actor_id=str(actor_id),
            event_type="dispute_opened",
            resource_type="dispute",
            resource_id=str(disp.id),
            transaction_reference=tx.transaction_reference,
            payload={"dispute_reference": disp.dispute_reference, "dispute_type": data.dispute_type},
        )
        db.commit()
        db.refresh(disp)
        return disp

    @staticmethod
    def resolve_dispute(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        arbiter_id: uuid.UUID,
        dispute_id: uuid.UUID,
        data: DisputeResolveRequest,
    ) -> Dispute:
        disp = db.scalar(
            select(Dispute).where(Dispute.id == dispute_id, Dispute.organisation_id == organisation_id)
        )
        if not disp:
            raise ProcuraError("DISPUTE_NOT_FOUND", "Dispute not found", status_code=404)
        if disp.status == "resolved":
            raise ProcuraError("DISPUTE_CLOSED", "Dispute is already resolved", status_code=409)
        tx = db.scalar(select(Transaction).where(Transaction.id == disp.transaction_id))
        po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.id == tx.purchase_order_id)) if tx else None
        req = db.scalar(select(Requisition).where(Requisition.id == po.requisition_id)) if po else None
        if req and arbiter_id == req.requester_id:
            raise ProcuraError("SOD_VIOLATION", "Requester cannot arbitrate their own dispute", status_code=403)
        if not data.shares or sum(data.shares.values()) != 100:
            raise ProcuraError("BAD_LIABILITY_SHARES", "Liability shares must sum to 100", status_code=400)

        disp.status = "resolved"
        disp.arbiter_user_id = arbiter_id
        disp.resolved_at = utcnow()
        disp.resolution = {
            "arbiter_id": str(arbiter_id),
            "accept_proposal": data.accept_proposal,
            "shares": data.shares,
            "note": data.note,
        }
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="human",
            actor_id=str(arbiter_id),
            event_type="dispute_resolved",
            resource_type="dispute",
            resource_id=str(disp.id),
            transaction_reference=tx.transaction_reference if tx else None,
            payload={"shares": data.shares, "note": data.note},
        )
        db.commit()
        db.refresh(disp)
        return disp
