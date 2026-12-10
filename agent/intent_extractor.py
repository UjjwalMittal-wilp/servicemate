"""Structured intent extraction using Pydantic schemas and configurable prompting modes."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

from agent.llm_client import BaseLLMClient, LLMResponse

IntentType = Literal[
    "check_bill",
    "check_outage",
    "get_meter_reading",
    "submit_meter_reading",
    "multi_step_meter_submit",
    "multi_query",
    "save_preference",
    "inspect_memory",
    "forget_memory",
    "confirm_action",
    "cancel_action",
    "out_of_scope",
]


class ExtractedIntent(BaseModel):
    """Structured JSON output produced by the intent extraction step."""

    intent: IntentType
    secondary_intent: str | None = None
    account_id: str | None = None
    billing_month: str | None = None
    area_code: str | None = None
    meter_reading: float | None = None
    memory_key: str | None = None
    memory_value: str | None = None
    required_fields_missing: list[str] = Field(default_factory=list)
    requires_confirmation: bool = False
    tool_name: str | None = None
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)


FEW_SHOT_EXAMPLES = """FEW_SHOT_EXAMPLES:
1. "Check my November 2026 bill for AC101" -> {"intent":"check_bill","account_id":"AC101","billing_month":"2026-11","required_fields_missing":[],"requires_confirmation":false,"tool_name":"check_bill","confidence":0.96}
2. "Is there a power cut in Sector 14?" -> {"intent":"check_outage","area_code":"AREA_BLR_14","required_fields_missing":[],"requires_confirmation":false,"tool_name":"check_outage","confidence":0.95}
3. "Submit meter reading 4950 kWh" -> {"intent":"submit_meter_reading","meter_reading":4950.0,"required_fields_missing":[],"requires_confirmation":true,"tool_name":"submit_meter_reading","confidence":0.95}
4. "Check my bill" -> {"intent":"check_bill","required_fields_missing":["billing_month"],"requires_confirmation":false,"tool_name":"check_bill","confidence":0.92}
"""


class IntentExtractor:
    """Extracts structured intents from customer messages using zero-shot or few-shot prompting."""

    def __init__(self, llm_client: BaseLLMClient, system_prompt: str, prompt_mode: str = "few_shot"):
        self.llm_client = llm_client
        self.system_prompt = system_prompt
        self.prompt_mode = prompt_mode

    def extract_raw(
        self,
        customer_message: str,
        context_summary: str = "",
        temperature: float = 0.0,
    ) -> LLMResponse:
        """Call the LLM to extract structured JSON intent."""
        examples_block = f"\n{FEW_SHOT_EXAMPLES}\n" if self.prompt_mode == "few_shot" else ""
        user_prompt = (
            f"EXTRACT_INTENT_JSON\n"
            f"{examples_block}"
            f"CONTEXT: {context_summary}\n"
            f"CUSTOMER_MESSAGE: {customer_message}\n"
            f"Return ONLY valid JSON matching ExtractedIntent."
        )
        return self.llm_client.generate(
            system_prompt=self.system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=1024,
        )
