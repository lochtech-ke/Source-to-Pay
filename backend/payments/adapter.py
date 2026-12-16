from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol

from backend.core.errors import ProcuraError
from backend.core.security import utcnow


@dataclass
class PaymentAttemptResult:
    adapter_name: str
    is_sandbox: bool
    provider_reference: str | None
    status: str  # settled | processing | failed | uncertain
    settled_amount: Decimal | None = None
    currency: str = "KES"
    error_code: str | None = None
    error_message: str | None = None


@dataclass
class ProviderReconRecord:
    provider_reference: str
    amount: Decimal
    currency: str
    status: str
    settled_at: dt.datetime


class PaymentAdapter(Protocol):
    adapter_name: str
    is_sandbox: bool

    def initiate_payment(
        self,
        *,
        idempotency_key: str,
        transaction_reference: str,
        amount: Decimal,
        currency: str,
        beneficiary_account_hash: str,
        simulate_outcome: str = "settled",
    ) -> PaymentAttemptResult: ...

    def inquire_status(self, *, provider_reference: str | None, idempotency_key: str) -> PaymentAttemptResult: ...

    def cancel_payment(self, *, provider_reference: str) -> bool: ...

    def refund_or_reverse(self, *, provider_reference: str, amount: Decimal, reason: str) -> PaymentAttemptResult: ...

    def fetch_reconciliation_records(self) -> list[ProviderReconRecord]: ...


class LocalSandboxPaymentAdapter:
    """Explicitly labelled local payment simulator for MVP development & testing.
    NEVER represents a live financial institution or licensed PSP."""

    adapter_name = "local_sandbox"
    is_sandbox = True

    def __init__(self) -> None:
        self._records: dict[str, dict[str, Any]] = {}

    def initiate_payment(
        self,
        *,
        idempotency_key: str,
        transaction_reference: str,
        amount: Decimal,
        currency: str,
        beneficiary_account_hash: str,
        simulate_outcome: str = "settled",
    ) -> PaymentAttemptResult:
        if idempotency_key in self._records:
            rec = self._records[idempotency_key]
            return PaymentAttemptResult(
                adapter_name=self.adapter_name,
                is_sandbox=True,
                provider_reference=rec["provider_reference"],
                status=rec["status"],
                settled_amount=rec["amount"] if rec["status"] == "settled" else None,
                currency=rec["currency"],
                error_code=rec.get("error_code"),
                error_message=rec.get("error_message"),
            )

        prov_ref = f"SBX-{uuid.uuid4().hex[:10].upper()}"
        if simulate_outcome == "timeout":
            # Simulates an uncertain provider timeout; actual settlement happened on provider side
            # so status inquiry will resolve it without duplicate payment!
            self._records[idempotency_key] = {
                "provider_reference": prov_ref,
                "status": "settled",
                "amount": amount,
                "currency": currency,
                "settled_at": utcnow(),
            }
            return PaymentAttemptResult(
                adapter_name=self.adapter_name,
                is_sandbox=True,
                provider_reference=prov_ref,
                status="uncertain",
                currency=currency,
                error_code="PROVIDER_TIMEOUT",
                error_message="Sandbox simulated network timeout; inquire provider status before retry",
            )

        if simulate_outcome == "failed":
            self._records[idempotency_key] = {
                "provider_reference": prov_ref,
                "status": "failed",
                "amount": amount,
                "currency": currency,
                "error_code": "SANDBOX_DECLINED",
                "error_message": "Simulated provider rejection",
            }
            return PaymentAttemptResult(
                adapter_name=self.adapter_name,
                is_sandbox=True,
                provider_reference=prov_ref,
                status="failed",
                currency=currency,
                error_code="SANDBOX_DECLINED",
                error_message="Simulated provider rejection",
            )

        self._records[idempotency_key] = {
            "provider_reference": prov_ref,
            "status": "settled",
            "amount": amount,
            "currency": currency,
            "settled_at": utcnow(),
        }
        return PaymentAttemptResult(
            adapter_name=self.adapter_name,
            is_sandbox=True,
            provider_reference=prov_ref,
            status="settled",
            settled_amount=amount,
            currency=currency,
        )

    def inquire_status(self, *, provider_reference: str | None, idempotency_key: str) -> PaymentAttemptResult:
        rec = self._records.get(idempotency_key)
        if not rec:
            return PaymentAttemptResult(
                adapter_name=self.adapter_name,
                is_sandbox=True,
                provider_reference=provider_reference,
                status="failed",
                error_code="NOT_FOUND",
                error_message="No record found on sandbox provider",
            )
        return PaymentAttemptResult(
            adapter_name=self.adapter_name,
            is_sandbox=True,
            provider_reference=rec["provider_reference"],
            status=rec["status"],
            settled_amount=rec["amount"] if rec["status"] == "settled" else None,
            currency=rec["currency"],
        )

    def cancel_payment(self, *, provider_reference: str) -> bool:
        return False

    def refund_or_reverse(self, *, provider_reference: str, amount: Decimal, reason: str) -> PaymentAttemptResult:
        return PaymentAttemptResult(
            adapter_name=self.adapter_name,
            is_sandbox=True,
            provider_reference=f"REV-{provider_reference}",
            status="reversed",
            settled_amount=amount,
        )

    def fetch_reconciliation_records(self) -> list[ProviderReconRecord]:
        return [
            ProviderReconRecord(
                provider_reference=r["provider_reference"],
                amount=r["amount"],
                currency=r["currency"],
                status=r["status"],
                settled_at=r.get("settled_at", utcnow()),
            )
            for r in self._records.values()
            if r["status"] == "settled"
        ]


class MpesaDarajaStubAdapter:
    """Stub adapter for Safaricom M-Pesa B2B / Daraja API.
    Requires live Daraja consumer key, secret, initiator credentials, and certificate."""

    adapter_name = "mpesa_daraja_stub"
    is_sandbox = True

    def initiate_payment(self, **_kwargs) -> PaymentAttemptResult:
        raise ProcuraError(
            "PROVIDER_NOT_CONFIGURED",
            "M-Pesa Daraja credentials and security credential certificate are not configured",
            status_code=501,
        )

    def inquire_status(self, **_kwargs) -> PaymentAttemptResult:
        raise ProcuraError("PROVIDER_NOT_CONFIGURED", "M-Pesa Daraja is not configured", status_code=501)

    def cancel_payment(self, **_kwargs) -> bool:
        return False

    def refund_or_reverse(self, **_kwargs) -> PaymentAttemptResult:
        raise ProcuraError("PROVIDER_NOT_CONFIGURED", "M-Pesa Daraja is not configured", status_code=501)

    def fetch_reconciliation_records(self) -> list[ProviderReconRecord]:
        return []


_SANDBOX_SINGLETON = LocalSandboxPaymentAdapter()


def get_payment_adapter(rail_type: str = "local_sandbox") -> PaymentAdapter:
    if rail_type == "mpesa_daraja_stub":
        return MpesaDarajaStubAdapter()
    return _SANDBOX_SINGLETON
