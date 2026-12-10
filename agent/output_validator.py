"""Code-level validation and recovery for structured LLM outputs (Task 2c)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from agent.intent_extractor import ExtractedIntent


@dataclass
class ValidationResult:
    """Result of validating and optionally recovering an LLM structured output."""

    valid: bool
    recovered: bool
    intent_obj: ExtractedIntent | None
    errors: list[str]


INTENT_TO_TOOL = {
    "check_bill": "check_bill",
    "check_outage": "check_outage",
    "get_meter_reading": "get_meter_reading",
    "submit_meter_reading": "submit_meter_reading",
    "multi_step_meter_submit": "get_meter_reading",
    "multi_query": "check_bill",
}


class OutputValidator:
    """Validates LLM JSON against Pydantic schema and domain business rules, with recovery."""

    @staticmethod
    def _extract_json_block(raw_text: str) -> str:
        """Strip markdown code fences or surrounding prose to isolate JSON."""
        stripped = raw_text.strip()
        fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", stripped, re.DOTALL)
        if fence_match:
            return fence_match.group(1)
        brace_match = re.search(r"\{.*\}", stripped, re.DOTALL)
        if brace_match:
            return brace_match.group(0)
        return stripped

    def validate_and_recover(
        self, raw_text: str, default_account_id: str | None = None
    ) -> ValidationResult:
        """Validate raw LLM output; attempt deterministic recovery if malformed or rule-violating."""
        errors: list[str] = []
        recovered = False

        json_str = self._extract_json_block(raw_text)
        if json_str != raw_text.strip():
            recovered = True

        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as exc:
            errors.append(f"JSONDecodeError: {exc}")
            # Safe fallback: do not execute any tool, ask for clarification
            fallback = ExtractedIntent(
                intent="out_of_scope",
                required_fields_missing=["clarification"],
                requires_confirmation=False,
                tool_name=None,
                confidence=0.0,
            )
            return ValidationResult(valid=False, recovered=False, intent_obj=fallback, errors=errors)

        # Business-rule normalization / recovery
        if not data.get("account_id") and default_account_id:
            data["account_id"] = default_account_id

        intent_name = data.get("intent")
        expected_tool = INTENT_TO_TOOL.get(intent_name)
        if expected_tool and data.get("tool_name") != expected_tool:
            errors.append(f"Tool mismatch for intent {intent_name}: got {data.get('tool_name')}")
            data["tool_name"] = expected_tool
            recovered = True

        if intent_name in {"submit_meter_reading", "multi_step_meter_submit"} and not data.get(
            "requires_confirmation"
        ):
            errors.append("Data-changing intent must require confirmation.")
            data["requires_confirmation"] = True
            recovered = True

        if data.get("billing_month"):
            if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", str(data["billing_month"])):
                errors.append(f"Invalid billing_month format: {data['billing_month']}")
                data["billing_month"] = None
                missing = list(data.get("required_fields_missing") or [])
                if "billing_month" not in missing:
                    missing.append("billing_month")
                data["required_fields_missing"] = missing
                recovered = True

        try:
            intent_obj = ExtractedIntent.model_validate(data)
        except Exception as exc:
            errors.append(f"SchemaValidationError: {exc}")
            fallback = ExtractedIntent(
                intent="out_of_scope",
                required_fields_missing=["clarification"],
                requires_confirmation=False,
                tool_name=None,
                confidence=0.0,
            )
            return ValidationResult(valid=False, recovered=False, intent_obj=fallback, errors=errors)

        return ValidationResult(
            valid=(len(errors) == 0),
            recovered=recovered,
            intent_obj=intent_obj,
            errors=errors,
        )
