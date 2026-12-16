from __future__ import annotations

import datetime as dt
import json
import re
from decimal import Decimal
from typing import Any, Protocol, TypeVar

import httpx
from pydantic import BaseModel

from backend.core.config import get_settings

T = TypeVar("T", bound=BaseModel)


class LLMProvider(Protocol):
    def generate_structured(self, *, system_prompt: str, user_prompt: str, schema: type[T]) -> T: ...


class DeterministicMockLLMProvider:
    """Offline deterministic structured parser for testing & CI without external API keys.
    Never invents external integrations; parses explicit quantities/amounts/categories safely."""

    @staticmethod
    def _parse_requisition(text: str) -> dict[str, Any]:
        lower = text.lower()
        qty_match = re.search(
            r"\b(\d+)\s*(?:no\.?|boxes|reams|pcs|pes|cartons|bags|kgs|litres|units|laptops|chairs|toner|cartridges|items)\b",
            lower,
        )
        qty = int(qty_match.group(1)) if qty_match else 1
        unit_match = re.search(
            r"\b\d+\s*(boxes|reams|pcs|pes|cartons|bags|kgs|litres|units|laptops|chairs)\b",
            lower,
        )
        unit = unit_match.group(1) if unit_match else "units"
        if unit == "pes":
            unit = "pcs"

        amt_match = re.search(
            r"(?:ksh|kes|usd|budget|est(?:imated)?(?:\s+cost)?|for)\s*[:=]?\s*([0-9][0-9,]*(?:\.\d{1,2})?)",
            lower,
        )
        est = Decimal(amt_match.group(1).replace(",", "")) if amt_match else Decimal(qty * 1000)

        currency = "USD" if "usd" in lower else "KES"
        if any(k in lower for k in ("gift card", "voucher")):
            cat = "gift_cards"
        elif any(k in lower for k in ("legal", "lawyer", "counsel")):
            cat = "legal_services"
        elif any(k in lower for k in ("construction", "water works", "earth movement", "compaction", "building")):
            cat = "construction"
        elif any(k in lower for k in ("pv power", "solar", "generator", "transformer")):
            cat = "energy_equipment"
        elif any(k in lower for k in ("truck", "crane", "vehicle", "meter testing")):
            cat = "machinery_fleet"
        elif any(k in lower for k in ("beef", "maize", "fruits", "rice", "sugar", "milk", "food")):
            cat = "food_supplies"
        elif any(k in lower for k in ("laptop", "monitor", "server", "printer", "it")):
            cat = "it_equipment"
        else:
            cat = "office_supplies"

        return {
            "title": text.strip()[:120] or "Procurement Request",
            "description": text.strip(),
            "category_name": cat,
            "quantity": max(qty, 1),
            "unit": unit,
            "estimated_amount": str(est),
            "currency": currency,
            "needed_by_date": (dt.date.today() + dt.timedelta(days=14)).isoformat(),
        }

    def generate_structured(self, *, system_prompt: str, user_prompt: str, schema: type[T]) -> T:
        name = schema.__name__
        if name == "StructuredRequisitionDraft":
            return schema.model_validate(self._parse_requisition(user_prompt))
        if name == "StructuredInvoiceExtraction":
            # Parse JSON payload if supplied in prompt; otherwise raise validation error
            try:
                raw = json.loads(user_prompt)
                return schema.model_validate(raw)
            except Exception as exc:
                raise ValueError(f"Mock LLM could not extract invoice JSON: {exc}") from exc
        raise ValueError(f"Unsupported schema '{name}' in DeterministicMockLLMProvider")


class OpenAICompatibleLLMProvider:
    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model

    def generate_structured(self, *, system_prompt: str, user_prompt: str, schema: type[T]) -> T:
        resp = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "response_format": {"type": "json_object"},
                "temperature": 0,
            },
            timeout=20.0,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        return schema.model_validate_json(content)


class AnthropicLLMProvider:
    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model

    def generate_structured(self, *, system_prompt: str, user_prompt: str, schema: type[T]) -> T:
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": self.model,
                "max_tokens": 1024,
                "system": system_prompt + "\nRespond ONLY with valid JSON matching the requested schema.",
                "messages": [{"role": "user", "content": user_prompt}],
            },
            timeout=20.0,
        )
        resp.raise_for_status()
        text = "".join(b.get("text", "") for b in resp.json().get("content", []) if b.get("type") == "text")
        return schema.model_validate_json(text)


class LLMGateway:
    """Model-independent gateway enforcing schema-validated structured outputs."""

    @staticmethod
    def get_provider() -> LLMProvider:
        settings = get_settings()
        if settings.llm_provider == "anthropic" and settings.anthropic_api_key:
            return AnthropicLLMProvider(settings.anthropic_api_key, settings.llm_model)
        if settings.llm_provider == "openai" and settings.openai_api_key:
            return OpenAICompatibleLLMProvider(settings.openai_api_key, settings.llm_model)
        return DeterministicMockLLMProvider()
