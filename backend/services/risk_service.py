from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.audit.service import AuditService
from backend.core.security import utcnow
from backend.models.authority import MandateLimit
from backend.models.finance import Dispute, RiskAssessment, Transaction
from backend.models.procurement import Supplier, SupplierBeneficiary


class RiskService:
    """Deterministic, explainable risk assessment and kill-switch control."""

    @staticmethod
    def evaluate_transaction_risk(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        supplier: Supplier,
        beneficiary: SupplierBeneficiary,
        mandate_id: uuid.UUID,
        amount: Decimal,
        injection_flags: list[str] | None = None,
        transaction_id: uuid.UUID | None = None,
    ) -> RiskAssessment:
        score = 0
        reasons: list[str] = []

        def add(pts: int, why: str) -> None:
            nonlocal score
            score += pts
            reasons.append(f"+{pts} {why}")

        prior_settled = db.scalar(
            select(func.count(Transaction.id)).where(
                Transaction.organisation_id == organisation_id,
                Transaction.supplier_id == supplier.id,
                Transaction.state == "SETTLED",
            )
        ) or 0
        if prior_settled == 0:
            add(15, "first_payment_to_supplier")

        if supplier.country_code != beneficiary.bank_country:
            add(30, f"bank_country_mismatch:{supplier.country_code}!={beneficiary.bank_country}")

        open_disputes = db.scalar(
            select(func.count(Dispute.id))
            .join(Transaction, Transaction.id == Dispute.transaction_id)
            .where(
                Dispute.organisation_id == organisation_id,
                Transaction.supplier_id == supplier.id,
                Dispute.status != "resolved",
            )
        ) or 0
        if open_disputes > 0:
            add(50, "supplier_has_open_dispute")

        lim = db.scalar(select(MandateLimit).where(MandateLimit.mandate_id == mandate_id))
        if lim and amount > lim.step_up_threshold:
            add(20, "amount_exceeds_step_up_threshold")

        hour_ago = utcnow() - dt.timedelta(hours=1)
        recent_count = db.scalar(
            select(func.count(Transaction.id)).where(
                Transaction.organisation_id == organisation_id,
                Transaction.mandate_id == mandate_id,
                Transaction.created_at >= hour_ago,
            )
        ) or 0
        if int(recent_count) >= 5:
            add(25, "high_transaction_velocity")

        if injection_flags:
            add(45, "prompt_injection_signals_detected")

        score = min(score, 100)
        if score >= 85:
            outcome = "deny"
        elif score >= 60:
            outcome = "hold"
        elif score >= 30:
            outcome = "step_up"
        else:
            outcome = "allow"

        assessment = RiskAssessment(
            organisation_id=organisation_id,
            subject_type="transaction",
            subject_id=str(transaction_id or supplier.id),
            transaction_id=transaction_id,
            score=score,
            outcome=outcome,
            reasons=reasons or ["+0 baseline_low_risk"],
        )
        db.add(assessment)
        db.flush()
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="system",
            actor_id="risk-engine",
            event_type="risk_assessed",
            resource_type="risk_assessment",
            resource_id=str(assessment.id),
            payload={"score": score, "outcome": outcome, "reasons": reasons},
        )
        return assessment
