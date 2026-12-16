from __future__ import annotations

import datetime as dt
import hmac
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.security import hmac_sha256_hex, sha256_hex, utcnow
from backend.models.audit import AuditEvent


class AuditService:
    """Append-only, per-tenant hash-chained and HMAC-sealed audit ledger."""

    @staticmethod
    def record(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        actor_type: str,
        actor_id: str,
        event_type: str,
        resource_type: str,
        resource_id: str,
        payload: dict[str, Any] | None = None,
        correlation_id: str | None = None,
        policy_version: int | None = None,
        mandate_version: int | None = None,
        transaction_reference: str | None = None,
    ) -> AuditEvent:
        last_event = db.scalar(
            select(AuditEvent)
            .where(AuditEvent.organisation_id == organisation_id)
            .order_by(AuditEvent.seq_number.desc())
            .limit(1)
        )
        seq_number = (last_event.seq_number + 1) if last_event else 1
        prev_hash = last_event.event_hash if last_event else "GENESIS"
        ts = utcnow()
        clean_payload = payload or {}

        body = {
            "organisation_id": str(organisation_id),
            "seq_number": seq_number,
            "ts": ts.isoformat(),
            "actor_type": actor_type,
            "actor_id": actor_id,
            "event_type": event_type,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "policy_version": policy_version,
            "mandate_version": mandate_version,
            "transaction_reference": transaction_reference,
            "payload": clean_payload,
            "prev_hash": prev_hash,
        }
        event_hash = sha256_hex(body)
        seal_key = get_settings().audit_hmac_seal_key
        hmac_seal = hmac_sha256_hex(seal_key, {"event_hash": event_hash, "seq_number": seq_number})

        row = AuditEvent(
            organisation_id=organisation_id,
            seq_number=seq_number,
            correlation_id=correlation_id or uuid.uuid4().hex,
            actor_type=actor_type,
            actor_id=actor_id,
            event_type=event_type,
            resource_type=resource_type,
            resource_id=resource_id,
            policy_version=policy_version,
            mandate_version=mandate_version,
            transaction_reference=transaction_reference,
            payload=clean_payload,
            prev_hash=prev_hash,
            event_hash=event_hash,
            hmac_seal=hmac_seal,
            created_at=ts,
        )
        db.add(row)
        db.flush()
        return row

    @staticmethod
    def verify_chain(db: Session, organisation_id: uuid.UUID) -> tuple[bool, int, str | None]:
        events = list(
            db.scalars(
                select(AuditEvent)
                .where(AuditEvent.organisation_id == organisation_id)
                .order_by(AuditEvent.seq_number.asc())
            )
        )
        seal_key = get_settings().audit_hmac_seal_key
        expected_prev = "GENESIS"
        for idx, ev in enumerate(events, start=1):
            if ev.seq_number != idx or ev.prev_hash != expected_prev:
                return False, len(events), f"chain break at seq {ev.seq_number}"
            ts = ev.created_at.replace(tzinfo=dt.timezone.utc) if ev.created_at.tzinfo is None else ev.created_at
            body = {
                "organisation_id": str(ev.organisation_id),
                "seq_number": ev.seq_number,
                "ts": ts.isoformat(),
                "actor_type": ev.actor_type,
                "actor_id": ev.actor_id,
                "event_type": ev.event_type,
                "resource_type": ev.resource_type,
                "resource_id": ev.resource_id,
                "policy_version": ev.policy_version,
                "mandate_version": ev.mandate_version,
                "transaction_reference": ev.transaction_reference,
                "payload": ev.payload,
                "prev_hash": ev.prev_hash,
            }
            if sha256_hex(body) != ev.event_hash:
                return False, len(events), f"payload hash mismatch at seq {ev.seq_number}"
            expected_seal = hmac_sha256_hex(
                seal_key, {"event_hash": ev.event_hash, "seq_number": ev.seq_number}
            )
            if not hmac.compare_digest(expected_seal, ev.hmac_seal):
                return False, len(events), f"invalid HMAC seal at seq {ev.seq_number}"
            expected_prev = ev.event_hash
        return True, len(events), None
