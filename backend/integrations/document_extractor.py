from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, Field

from backend.agents.specialists import InvoiceAgent


class ExtractedInvoiceData(BaseModel):
    invoice_number: str = Field(min_length=2, max_length=80)
    supplier_code: str | None = None
    quantity_invoiced: int = Field(ge=1)
    unit_price: str
    subtotal_amount: str
    tax_amount: str = "0.00"
    total_amount: str
    currency: str = "KES"
    bank_account_hint: str | None = None
    provider_name: str = "structured_json"
    injection_flags: list[str] = Field(default_factory=list)


class DocumentExtractor(Protocol):
    """Swappable OCR / AI document extraction abstraction."""

    def extract_invoice(self, raw_document: dict[str, Any]) -> ExtractedInvoiceData: ...


class StructuredDocumentExtractor:
    """Validates uploaded invoice payloads before financial matching; flags injection patterns."""

    def extract_invoice(self, raw_document: dict[str, Any]) -> ExtractedInvoiceData:
        _validated, flags = InvoiceAgent.sanitize_and_validate(
            {
                "invoice_number": raw_document.get("invoice_number"),
                "supplier_code": raw_document.get("supplier_code"),
                "subtotal_amount": raw_document.get("subtotal_amount"),
                "tax_amount": raw_document.get("tax_amount", "0.00"),
                "total_amount": raw_document.get("total_amount"),
                "currency": raw_document.get("currency", "KES"),
                "bank_account_hint": raw_document.get("bank_account_hint"),
            }
        )
        return ExtractedInvoiceData(
            invoice_number=str(raw_document["invoice_number"]),
            supplier_code=raw_document.get("supplier_code"),
            quantity_invoiced=int(raw_document["quantity_invoiced"]),
            unit_price=str(raw_document["unit_price"]),
            subtotal_amount=str(raw_document["subtotal_amount"]),
            tax_amount=str(raw_document.get("tax_amount", "0.00")),
            total_amount=str(raw_document["total_amount"]),
            currency=str(raw_document.get("currency", "KES")).upper(),
            bank_account_hint=raw_document.get("bank_account_hint"),
            provider_name="structured_json",
            injection_flags=flags,
        )


def get_document_extractor() -> DocumentExtractor:
    return StructuredDocumentExtractor()
