from __future__ import annotations

import datetime as dt
import hmac
import threading
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.audit.service import AuditService
from backend.core.config import get_settings
from backend.core.errors import ProcuraError
from backend.core.security import hmac_sha256_hex, sha256_hex, utcnow
from backend.models.authority import (
    Approval,
    Consent,
    ExposureReservation,
    Mandate,
    MandateLimit,
)
from backend.models.identity import Agent, Department
from backend.schemas.authority import MandateCreate

# Local process lock for SQLite concurrency tests where SELECT FOR UPDATE is a no-op
_SQLITE_RESERVATION_LOCK = threading.Lock()


def _as_utc(ts: dt.datetime) -> dt.datetime:
    return ts.replace(tzinfo=dt.timezone.utc) if ts.tzinfo is None else ts


def _mandate_canonical_body(m: Mandate, lim: MandateLimit | None) -> dict[str, Any]:
    return {
        "mandate_reference": m.mandate_reference,
        "version": m.version,
        "organisation_id": str(m.organisation_id),
        "agent_id": str(m.agent_id),
        "issued_by": str(m.issued_by),
        "permitted_categories": sorted(m.permitted_categories),
        "permitted_tx_types": sorted(m.permitted_tx_types),
        "permitted_suppliers": sorted(m.permitted_suppliers),
        "permitted_currencies": sorted(m.permitted_currencies),
        "permitted_rails": sorted(m.permitted_rails),
        "permitted_countries": sorted(m.permitted_countries),
        "valid_from": _as_utc(m.valid_from).isoformat(),
        "valid_until": _as_utc(m.valid_until).isoformat(),
        "limits": {
            "currency": lim.currency,
            "max_per_transaction": str(lim.max_per_transaction),
            "daily_limit": str(lim.daily_limit),
            "monthly_limit": str(lim.monthly_limit),
            "aggregate_exposure_limit": str(lim.aggregate_exposure_limit),
            "step_up_threshold": str(lim.step_up_threshold),
            "max_tx_per_day": lim.max_tx_per_day,
        }
        if lim
        else {},
    }


class MandateService:
    @staticmethod
    def issue_mandate(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        issuer_user_id: uuid.UUID,
        data: MandateCreate,
    ) -> Mandate:
        agent = db.scalar(select(Agent).where(Agent.id == data.agent_id, Agent.organisation_id == organisation_id))
        if not agent:
            raise ProcuraError("AGENT_NOT_FOUND", "Agent not found in organisation", status_code=404)

        now = utcnow()
        valid_from = _as_utc(data.valid_from) if data.valid_from else now
        valid_until = _as_utc(data.valid_until) if data.valid_until else (valid_from + dt.timedelta(days=data.valid_days))
        if valid_until <= valid_from:
            raise ProcuraError("INVALID_MANDATE_WINDOW", "valid_until must be after valid_from", status_code=400)

        ref = data.mandate_reference or f"MND-{uuid.uuid4().hex[:8].upper()}"
        latest = db.scalar(
            select(Mandate)
            .where(Mandate.organisation_id == organisation_id, Mandate.mandate_reference == ref)
            .order_by(Mandate.version.desc())
            .limit(1)
        )
        version = 1
        parent_id = None
        if latest:
            version = latest.version + 1
            parent_id = latest.id
            if latest.status == "active":
                latest.status = "superseded"

        mandate = Mandate(
            organisation_id=organisation_id,
            mandate_reference=ref,
            version=version,
            parent_mandate_id=parent_id,
            agent_id=agent.id,
            issued_by=issuer_user_id,
            permitted_categories=sorted(set(data.permitted_categories)),
            permitted_tx_types=sorted(set(data.permitted_tx_types)),
            permitted_suppliers=sorted({str(s) for s in data.permitted_suppliers}),
            permitted_currencies=sorted({c.upper() for c in data.permitted_currencies}),
            permitted_rails=sorted(set(data.permitted_rails)),
            permitted_countries=sorted({c.upper() for c in data.permitted_countries}),
            approval_rules=data.approval_rules,
            valid_from=valid_from,
            valid_until=valid_until,
            status="active",
            signature="pending",
        )
        db.add(mandate)
        db.flush()

        lim = MandateLimit(
            organisation_id=organisation_id,
            mandate_id=mandate.id,
            currency=data.limits.currency.upper(),
            max_per_transaction=data.limits.max_per_transaction,
            daily_limit=data.limits.daily_limit,
            monthly_limit=data.limits.monthly_limit,
            aggregate_exposure_limit=data.limits.aggregate_exposure_limit,
            step_up_threshold=data.limits.step_up_threshold,
            max_tx_per_day=data.limits.max_tx_per_day,
            version=version,
        )
        db.add(lim)
        db.flush()

        sig_key = get_settings().audit_hmac_seal_key
        mandate.signature = hmac_sha256_hex(sig_key, _mandate_canonical_body(mandate, lim))

        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="human",
            actor_id=str(issuer_user_id),
            event_type="mandate_issued",
            resource_type="mandate",
            resource_id=str(mandate.id),
            mandate_version=mandate.version,
            payload={
                "mandate_reference": mandate.mandate_reference,
                "agent_id": str(agent.id),
                "max_per_transaction": str(lim.max_per_transaction),
                "aggregate_exposure_limit": str(lim.aggregate_exposure_limit),
            },
        )
        db.commit()
        db.refresh(mandate)
        return mandate

    @staticmethod
    def revoke_mandate(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        revoker_user_id: uuid.UUID,
        mandate_id: uuid.UUID,
        reason: str,
    ) -> Mandate:
        mandate = db.scalar(select(Mandate).where(Mandate.id == mandate_id, Mandate.organisation_id == organisation_id))
        if not mandate:
            raise ProcuraError("MANDATE_NOT_FOUND", "Mandate not found", status_code=404)
        if mandate.status == "revoked":
            return mandate
        mandate.status = "revoked"
        mandate.revoked_at = utcnow()
        mandate.revoked_by = revoker_user_id
        mandate.revocation_reason = reason
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="human",
            actor_id=str(revoker_user_id),
            event_type="mandate_revoked",
            resource_type="mandate",
            resource_id=str(mandate.id),
            mandate_version=mandate.version,
            payload={"mandate_reference": mandate.mandate_reference, "reason": reason},
        )
        db.commit()
        db.refresh(mandate)
        return mandate

    @staticmethod
    def verify_mandate(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        mandate_id: uuid.UUID,
        agent_id: uuid.UUID,
        category: str | None = None,
        tx_type: str | None = None,
        supplier_id: uuid.UUID | None = None,
        currency: str | None = None,
        rail: str | None = None,
        country: str | None = None,
        amount: Decimal | None = None,
    ) -> Mandate:
        mandate = db.scalar(select(Mandate).where(Mandate.id == mandate_id, Mandate.organisation_id == organisation_id))
        if not mandate:
            raise ProcuraError("MANDATE_INVALID", "Mandate does not exist in tenant", status_code=403)
        if mandate.agent_id != agent_id:
            raise ProcuraError("MANDATE_INVALID", "Mandate is not assigned to this agent", status_code=403)
        if mandate.status != "active":
            raise ProcuraError("MANDATE_REVOKED_OR_INACTIVE", f"Mandate status is '{mandate.status}'", status_code=403)

        now = utcnow()
        if not (_as_utc(mandate.valid_from) <= now <= _as_utc(mandate.valid_until)):
            raise ProcuraError("MANDATE_EXPIRED", "Mandate is outside its validity window", status_code=403)

        lim = db.scalar(select(MandateLimit).where(MandateLimit.mandate_id == mandate.id))
        sig_key = get_settings().audit_hmac_seal_key
        expected_sig = hmac_sha256_hex(sig_key, _mandate_canonical_body(mandate, lim))
        if not hmac.compare_digest(expected_sig, mandate.signature):
            raise ProcuraError("MANDATE_TAMPERED", "Mandate cryptographic signature failed", status_code=403)

        if category and category not in mandate.permitted_categories:
            raise ProcuraError("MANDATE_SCOPE_VIOLATION", f"Category '{category}' not permitted", status_code=403)
        if tx_type and tx_type not in mandate.permitted_tx_types:
            raise ProcuraError("MANDATE_SCOPE_VIOLATION", f"Transaction type '{tx_type}' not permitted", status_code=403)
        if supplier_id and mandate.permitted_suppliers and str(supplier_id) not in mandate.permitted_suppliers:
            raise ProcuraError("MANDATE_SCOPE_VIOLATION", "Supplier not permitted by mandate", status_code=403)
        if currency and currency.upper() not in mandate.permitted_currencies:
            raise ProcuraError("MANDATE_SCOPE_VIOLATION", f"Currency '{currency}' not permitted", status_code=403)
        if rail and rail not in mandate.permitted_rails:
            raise ProcuraError("MANDATE_SCOPE_VIOLATION", f"Payment rail '{rail}' not permitted", status_code=403)
        if country and mandate.permitted_countries and country.upper() not in mandate.permitted_countries:
            raise ProcuraError("MANDATE_SCOPE_VIOLATION", f"Country '{country}' not permitted", status_code=403)
        if amount is not None and lim and amount > lim.max_per_transaction:
            raise ProcuraError(
                "LIMIT_EXCEEDED",
                f"Amount {amount} exceeds mandate per-transaction limit {lim.max_per_transaction}",
                status_code=403,
            )
        return mandate


class ConsentService:
    @staticmethod
    def grant(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        principal_user_id: uuid.UUID,
        purpose: str,
        terms_version: str,
        constraints: dict[str, Any],
        ttl_days: int,
    ) -> Consent:
        now = utcnow()
        exp = now + dt.timedelta(days=ttl_days)
        evidence_hash = sha256_hex(
            {
                "org": str(organisation_id),
                "user": str(principal_user_id),
                "purpose": purpose,
                "terms_version": terms_version,
                "constraints": constraints,
                "granted_at": now.isoformat(),
            }
        )
        consent = Consent(
            organisation_id=organisation_id,
            principal_user_id=principal_user_id,
            purpose=purpose,
            terms_version=terms_version,
            constraints=constraints,
            evidence_hash=evidence_hash,
            granted_at=now,
            expires_at=exp,
        )
        db.add(consent)
        db.flush()
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="human",
            actor_id=str(principal_user_id),
            event_type="consent_granted",
            resource_type="consent",
            resource_id=str(consent.id),
            payload={"purpose": purpose, "evidence_hash": evidence_hash},
        )
        db.commit()
        db.refresh(consent)
        return consent

    @staticmethod
    def revoke(db: Session, *, organisation_id: uuid.UUID, actor_id: uuid.UUID, consent_id: uuid.UUID) -> Consent:
        c = db.scalar(select(Consent).where(Consent.id == consent_id, Consent.organisation_id == organisation_id))
        if not c:
            raise ProcuraError("CONSENT_NOT_FOUND", "Consent record not found", status_code=404)
        c.revoked_at = utcnow()
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="human",
            actor_id=str(actor_id),
            event_type="consent_revoked",
            resource_type="consent",
            resource_id=str(c.id),
            payload={"purpose": c.purpose},
        )
        db.commit()
        db.refresh(c)
        return c

    @staticmethod
    def verify_active(db: Session, *, organisation_id: uuid.UUID, purpose: str) -> Consent:
        now = utcnow()
        c = db.scalar(
            select(Consent)
            .where(
                Consent.organisation_id == organisation_id,
                Consent.purpose == purpose,
                Consent.revoked_at.is_(None),
            )
            .order_by(Consent.granted_at.desc())
            .limit(1)
        )
        if not c or _as_utc(c.expires_at) <= now:
            raise ProcuraError("CONSENT_MISSING", f"No active consent found for purpose '{purpose}'", status_code=403)
        return c


class LimitAndExposureService:
    @staticmethod
    def reserve_exposure(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        mandate_id: uuid.UUID,
        department_id: uuid.UUID,
        amount: Decimal,
        currency: str,
        requisition_id: uuid.UUID | None = None,
        transaction_id: uuid.UUID | None = None,
        ttl_minutes: int = 30,
    ) -> ExposureReservation:
        if amount <= Decimal("0"):
            raise ProcuraError("INVALID_AMOUNT", "Reservation amount must be positive", status_code=400)

        with _SQLITE_RESERVATION_LOCK:
            lim_stmt = select(MandateLimit).where(
                MandateLimit.mandate_id == mandate_id, MandateLimit.organisation_id == organisation_id
            )
            dept_stmt = select(Department).where(
                Department.id == department_id, Department.organisation_id == organisation_id
            )
            if db.bind and db.bind.dialect.name == "postgresql":
                lim_stmt = lim_stmt.with_for_update()
                dept_stmt = dept_stmt.with_for_update()

            lim = db.scalar(lim_stmt)
            if not lim:
                raise ProcuraError("MANDATE_LIMITS_MISSING", "Mandate limits missing", status_code=403)
            dept = db.scalar(dept_stmt)
            if not dept:
                raise ProcuraError("DEPARTMENT_NOT_FOUND", "Department not found", status_code=404)

            if amount > lim.max_per_transaction:
                raise ProcuraError(
                    "LIMIT_EXCEEDED",
                    f"Amount {amount} exceeds per-transaction limit {lim.max_per_transaction}",
                    status_code=403,
                )

            now = utcnow()
            day_ago = now - dt.timedelta(hours=24)
            month_ago = now - dt.timedelta(days=30)

            active_statuses = ("reserved", "committed")
            daily_used = db.scalar(
                select(func.coalesce(func.sum(ExposureReservation.amount), 0)).where(
                    ExposureReservation.mandate_id == mandate_id,
                    ExposureReservation.status.in_(active_statuses),
                    ExposureReservation.created_at >= day_ago,
                )
            ) or Decimal("0")
            daily_count = db.scalar(
                select(func.count(ExposureReservation.id)).where(
                    ExposureReservation.mandate_id == mandate_id,
                    ExposureReservation.status.in_(active_statuses),
                    ExposureReservation.created_at >= day_ago,
                )
            ) or 0
            monthly_used = db.scalar(
                select(func.coalesce(func.sum(ExposureReservation.amount), 0)).where(
                    ExposureReservation.mandate_id == mandate_id,
                    ExposureReservation.status.in_(active_statuses),
                    ExposureReservation.created_at >= month_ago,
                )
            ) or Decimal("0")
            aggregate_used = db.scalar(
                select(func.coalesce(func.sum(ExposureReservation.amount), 0)).where(
                    ExposureReservation.mandate_id == mandate_id,
                    ExposureReservation.status.in_(active_statuses),
                )
            ) or Decimal("0")

            if Decimal(str(daily_used)) + amount > lim.daily_limit:
                raise ProcuraError("LIMIT_EXCEEDED", "Mandate daily spending limit exceeded", status_code=403)
            if int(daily_count) + 1 > lim.max_tx_per_day:
                raise ProcuraError("LIMIT_EXCEEDED", "Mandate max daily transaction count exceeded", status_code=403)
            if Decimal(str(monthly_used)) + amount > lim.monthly_limit:
                raise ProcuraError("LIMIT_EXCEEDED", "Mandate monthly spending limit exceeded", status_code=403)
            if Decimal(str(aggregate_used)) + amount > lim.aggregate_exposure_limit:
                raise ProcuraError("EXPOSURE_LIMIT_EXCEEDED", "Mandate aggregate exposure limit exceeded", status_code=403)

            dept_used = db.scalar(
                select(func.coalesce(func.sum(ExposureReservation.amount), 0)).where(
                    ExposureReservation.department_id == department_id,
                    ExposureReservation.status.in_(active_statuses),
                )
            ) or Decimal("0")
            if Decimal(str(dept_used)) + amount > dept.budget_allocated:
                raise ProcuraError("INSUFFICIENT_BUDGET", "Department budget exceeded", status_code=403)

            res = ExposureReservation(
                organisation_id=organisation_id,
                mandate_id=mandate_id,
                department_id=department_id,
                requisition_id=requisition_id,
                transaction_id=transaction_id,
                amount=amount,
                currency=currency.upper(),
                status="reserved",
                expires_at=now + dt.timedelta(minutes=ttl_minutes),
            )
            db.add(res)
            db.commit()
            db.refresh(res)
            return res

    @staticmethod
    def commit_reservation(db: Session, reservation_id: uuid.UUID) -> ExposureReservation:
        res = db.scalar(select(ExposureReservation).where(ExposureReservation.id == reservation_id))
        if not res or res.status not in ("reserved", "committed"):
            raise ProcuraError("RESERVATION_INVALID", "Reservation cannot be committed", status_code=409)
        res.status = "committed"
        res.version += 1
        db.flush()
        return res

    @staticmethod
    def release_reservation(db: Session, reservation_id: uuid.UUID) -> ExposureReservation:
        res = db.scalar(select(ExposureReservation).where(ExposureReservation.id == reservation_id))
        if not res:
            raise ProcuraError("RESERVATION_NOT_FOUND", "Reservation not found", status_code=404)
        if res.status == "reserved":
            res.status = "released"
            res.version += 1
            db.flush()
        return res


class ApprovalService:
    @staticmethod
    def request_approval(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        subject_type: str,
        subject_id: uuid.UUID,
        required_role: str,
        requester_user_id: uuid.UUID,
        requested_by_actor: str,
        challenge_digest: str | None = None,
    ) -> Approval:
        approval = Approval(
            organisation_id=organisation_id,
            subject_type=subject_type,
            subject_id=subject_id,
            required_role=required_role,
            requester_user_id=requester_user_id,
            requested_by_actor=requested_by_actor,
            decision="pending",
            challenge_digest=challenge_digest,
        )
        db.add(approval)
        db.flush()
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="system",
            actor_id=requested_by_actor,
            event_type="approval_requested",
            resource_type=subject_type,
            resource_id=str(subject_id),
            payload={"approval_id": str(approval.id), "required_role": required_role},
        )
        db.commit()
        db.refresh(approval)
        return approval

    @staticmethod
    def decide(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        approval_id: uuid.UUID,
        approver_user_id: uuid.UUID,
        approver_roles: list[str],
        approved: bool,
        comment: str | None = None,
    ) -> Approval:
        approval = db.scalar(
            select(Approval).where(Approval.id == approval_id, Approval.organisation_id == organisation_id)
        )
        if not approval:
            raise ProcuraError("APPROVAL_NOT_FOUND", "Approval request not found", status_code=404)
        if approval.decision != "pending":
            raise ProcuraError("APPROVAL_ALREADY_DECIDED", f"Approval already {approval.decision}", status_code=409)
        if approver_user_id == approval.requester_user_id:
            raise ProcuraError(
                "SOD_VIOLATION",
                "Segregation of duties violation: requester cannot approve their own request",
                status_code=403,
            )
        if approval.required_role not in approver_roles and "enterprise_admin" not in approver_roles:
            raise ProcuraError(
                "INSUFFICIENT_APPROVAL_AUTHORITY",
                f"Role '{approval.required_role}' is required to decide this approval",
                status_code=403,
            )

        approval.approver_user_id = approver_user_id
        approval.decision = "approved" if approved else "rejected"
        approval.comment = comment
        approval.decided_at = utcnow()
        AuditService.record(
            db,
            organisation_id=organisation_id,
            actor_type="human",
            actor_id=str(approver_user_id),
            event_type=f"approval_{approval.decision}",
            resource_type=approval.subject_type,
            resource_id=str(approval.subject_id),
            payload={"approval_id": str(approval.id), "comment": comment},
        )
        db.commit()
        db.refresh(approval)
        return approval
