"""Modular LLM client supporting deterministic mode, Ollama, and OpenAI-compatible APIs."""

from __future__ import annotations

import json
import os
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import requests

from memory.memory_manager import estimate_tokens


@dataclass
class LLMResponse:
    """Standardized response from any LLM backend."""

    text: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    model_name: str
    provider: str


class BaseLLMClient(ABC):
    """Abstract base class for modular LLM inference."""

    provider: str = "base"

    def __init__(self, model_name: str):
        self.model_name = model_name

    @abstractmethod
    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 400,
    ) -> LLMResponse:
        """Generate a completion and return token/latency metrics."""


class DeterministicLLMClient(BaseLLMClient):
    """Deterministic local inference client for reproducible tests without an API key."""

    provider = "deterministic"

    def __init__(self, model_name: str = "deterministic-v1"):
        super().__init__(model_name=model_name)

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 400,
    ) -> LLMResponse:
        t0 = time.perf_counter()
        in_tok = estimate_tokens(system_prompt) + estimate_tokens(user_prompt)

        # If this is a structured intent extraction prompt, emit strict JSON
        if "EXTRACT_INTENT_JSON" in user_prompt:
            # Extract the raw customer message from the prompt
            msg_match = re.search(r"CUSTOMER_MESSAGE:\s*(.+?)(?:\n|$)", user_prompt, re.DOTALL)
            raw_msg = msg_match.group(1).strip() if msg_match else user_prompt.strip()
            mode = "few_shot" if "FEW_SHOT_EXAMPLES" in user_prompt else "zero_shot"
            payload = self._deterministic_intent_parse(raw_msg, mode=mode)
            text = json.dumps(payload)
        else:
            # Natural-language response synthesis
            text = f"Processed request deterministically ({self.model_name})."

        out_tok = estimate_tokens(text)
        # Simulate realistic small latency difference by model variant
        if "fast" in self.model_name:
            time.sleep(0.002)
        else:
            time.sleep(0.005)
        latency_ms = round((time.perf_counter() - t0) * 1000, 3)

        return LLMResponse(
            text=text,
            input_tokens=in_tok,
            output_tokens=out_tok,
            latency_ms=latency_ms,
            model_name=self.model_name,
            provider=self.provider,
        )

    @staticmethod
    def _deterministic_intent_parse(message: str, mode: str = "few_shot") -> dict[str, Any]:
        """Rule-backed deterministic parser simulating structured JSON output from an LLM."""
        lower = message.lower().strip()

        # Account ID extraction (e.g. AC101, AC202)
        acc_match = re.search(r"\b(ac\d{3})\b", lower)
        account_id = acc_match.group(1).upper() if acc_match else None

        # Billing month extraction (YYYY-MM or month names)
        month_match = re.search(r"\b(20\d{2}-(?:0[1-9]|1[0-2]))\b", lower)
        billing_month = month_match.group(1) if month_match else None
        if not billing_month:
            month_map = {
                "january": "2026-01", "february": "2026-02", "march": "2026-03",
                "april": "2026-04", "may": "2026-05", "june": "2026-06",
                "july": "2026-07", "august": "2026-08", "september": "2026-09",
                "october": "2026-10", "november": "2026-11", "december": "2026-12",
                "nov": "2026-11", "oct": "2026-10", "sep": "2026-09",
            }
            for k, v in month_map.items():
                if re.search(rf"\b{k}\b", lower):
                    billing_month = v
                    break

        # Area code / name extraction
        area_match = re.search(r"\b(area_blr_\d{2})\b", lower)
        area_code = area_match.group(1).upper() if area_match else None
        if not area_code:
            if "sector 14" in lower:
                area_code = "AREA_BLR_14"
            elif "indiranagar" in lower:
                area_code = "AREA_BLR_08"
            elif "koramangala" in lower:
                area_code = "AREA_BLR_01"

        # Meter reading number extraction (ignore account numbers and dates)
        cleaned_for_num = re.sub(r"\b(ac\d+|20\d{2}-\d{2}|sector\s*\d+)\b", " ", lower)
        num_match = re.search(r"(-?\d+(?:\.\d+)?)\s*(?:kwh|units|reading)?", cleaned_for_num)
        meter_reading = float(num_match.group(1)) if num_match and any(w in lower for w in ["meter", "reading", "submit", "kwh", "units"]) else None

        # Confirmation / cancellation
        if lower in {"yes", "confirm", "yes confirm", "please confirm", "go ahead", "proceed", "ok confirm"} or (
            re.search(r"\bconfirm\b", lower) and not re.search(r"\bsubmit\b", lower)
        ):
            return {
                "intent": "confirm_action",
                "account_id": account_id,
                "required_fields_missing": [],
                "requires_confirmation": False,
                "tool_name": None,
                "confidence": 0.98,
            }
        if lower in {"no", "cancel", "abort", "stop", "don't submit"}:
            return {
                "intent": "cancel_action",
                "account_id": account_id,
                "required_fields_missing": [],
                "requires_confirmation": False,
                "tool_name": None,
                "confidence": 0.97,
            }

        # Memory inspection / forget / save preference
        if "what do you remember" in lower or "my memory" in lower or "remember about me" in lower:
            return {
                "intent": "inspect_memory",
                "account_id": account_id,
                "required_fields_missing": [],
                "requires_confirmation": False,
                "tool_name": None,
                "confidence": 0.96,
            }

        if lower.startswith("forget ") or "forget my " in lower or "delete my " in lower:
            target = re.sub(r"^(?:please\s+)?(?:forget|delete)\s+(?:my\s+)?", "", lower).strip(" .?!")
            return {
                "intent": "forget_memory",
                "account_id": account_id,
                "memory_key": target,
                "required_fields_missing": [] if target else ["memory_key"],
                "requires_confirmation": False,
                "tool_name": None,
                "confidence": 0.94,
            }

        if any(p in lower for p in ["prefer ", "preference", "remember that i ", "always send me"]):
            val = message.strip()
            key = "preferred_contact" if any(k in lower for k in ["sms", "email", "whatsapp", "call"]) else "customer_preference"
            return {
                "intent": "save_preference",
                "account_id": account_id,
                "memory_key": key,
                "memory_value": val,
                "required_fields_missing": [],
                "requires_confirmation": True,
                "tool_name": None,
                "confidence": 0.92,
            }

        # Multi-request detection (e.g., bill + outage)
        wants_bill = any(w in lower for w in ["bill", "amount", "due", "payment"])
        wants_outage = any(w in lower for w in ["outage", "power cut", "blackout", "electricity out", "power status"])
        wants_submit = any(w in lower for w in ["submit", "update reading", "new reading", "record reading"])
        wants_prev_reading = any(w in lower for w in ["previous reading", "last reading", "meter reading", "get reading"]) and not wants_submit

        if wants_bill and wants_outage:
            missing = []
            if not billing_month:
                missing.append("billing_month")
            if not area_code:
                missing.append("area_code")
            return {
                "intent": "multi_query",
                "secondary_intent": "check_outage",
                "account_id": account_id,
                "billing_month": billing_month,
                "area_code": area_code,
                "required_fields_missing": missing,
                "requires_confirmation": False,
                "tool_name": "check_bill",
                "confidence": 0.93,
            }

        # Multi-step: check previous reading then submit
        if wants_submit and ("check" in lower or "previous" in lower or "compare" in lower or "first" in lower):
            missing = [] if meter_reading is not None else ["meter_reading"]
            return {
                "intent": "multi_step_meter_submit",
                "account_id": account_id,
                "meter_reading": meter_reading,
                "required_fields_missing": missing,
                "requires_confirmation": True,
                "tool_name": "get_meter_reading",
                "confidence": 0.94,
            }

        if wants_submit:
            missing = [] if meter_reading is not None else ["meter_reading"]
            return {
                "intent": "submit_meter_reading",
                "account_id": account_id,
                "meter_reading": meter_reading,
                "required_fields_missing": missing,
                "requires_confirmation": True,
                "tool_name": "submit_meter_reading",
                "confidence": 0.95,
            }

        if wants_prev_reading:
            return {
                "intent": "get_meter_reading",
                "account_id": account_id,
                "required_fields_missing": [],
                "requires_confirmation": False,
                "tool_name": "get_meter_reading",
                "confidence": 0.95,
            }

        if wants_bill:
            missing = [] if billing_month else ["billing_month"]
            return {
                "intent": "check_bill",
                "account_id": account_id,
                "billing_month": billing_month,
                "required_fields_missing": missing,
                "requires_confirmation": False,
                "tool_name": "check_bill",
                "confidence": 0.96,
            }

        if wants_outage:
            missing = [] if area_code else ["area_code"]
            return {
                "intent": "check_outage",
                "area_code": area_code,
                "required_fields_missing": missing,
                "requires_confirmation": False,
                "tool_name": "check_outage",
                "confidence": 0.95,
            }

        # Out of scope
        return {
            "intent": "out_of_scope",
            "account_id": account_id,
            "required_fields_missing": [],
            "requires_confirmation": False,
            "tool_name": None,
            "confidence": 0.90 if mode == "few_shot" else 0.82,
        }


class OllamaLLMClient(BaseLLMClient):
    """Ollama local LLM client."""

    provider = "ollama"

    def __init__(
        self,
        model_name: str = "llama3.2:3b",
        base_url: str = "http://localhost:11434",
        timeout: int | None = None,
    ):
        super().__init__(model_name=model_name)
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout or int(os.getenv("SERVICEMATE_LLM_TIMEOUT", "180"))

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 400,
    ) -> LLMResponse:
        t0 = time.perf_counter()
        resp = requests.post(
            f"{self.base_url}/api/chat",
            json={
                "model": self.model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "stream": False,
                "options": {"temperature": temperature, "num_predict": max_tokens},
            },
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        text = data.get("message", {}).get("content", "")
        in_tok = data.get("prompt_eval_count") or (
            estimate_tokens(system_prompt) + estimate_tokens(user_prompt)
        )
        out_tok = data.get("eval_count") or estimate_tokens(text)
        latency_ms = round((time.perf_counter() - t0) * 1000, 3)
        return LLMResponse(
            text=text,
            input_tokens=int(in_tok),
            output_tokens=int(out_tok),
            latency_ms=latency_ms,
            model_name=self.model_name,
            provider=self.provider,
        )


class OpenAICompatibleLLMClient(BaseLLMClient):
    """OpenAI-compatible chat completions client."""

    provider = "openai_compatible"

    def __init__(
        self,
        model_name: str = "gpt-4o-mini",
        api_base: str = "https://api.openai.com/v1",
        api_key: str = "",
        timeout: int | None = None,
    ):
        super().__init__(model_name=model_name)
        self.api_base = api_base.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout or int(os.getenv("SERVICEMATE_LLM_TIMEOUT", "180"))

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 400,
    ) -> LLMResponse:
        t0 = time.perf_counter()
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        resp = requests.post(
            f"{self.api_base}/chat/completions",
            headers=headers,
            json={
                "model": self.model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": temperature,
                "max_tokens": max_tokens,
            },
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        msg = data["choices"][0]["message"]
        text = msg.get("content") or msg.get("reasoning_content") or ""
        usage = data.get("usage", {})
        in_tok = usage.get("prompt_tokens") or (
            estimate_tokens(system_prompt) + estimate_tokens(user_prompt)
        )
        out_tok = usage.get("completion_tokens") or estimate_tokens(text)
        latency_ms = round((time.perf_counter() - t0) * 1000, 3)
        return LLMResponse(
            text=text,
            input_tokens=int(in_tok),
            output_tokens=int(out_tok),
            latency_ms=latency_ms,
            model_name=self.model_name,
            provider=self.provider,
        )


def create_llm_client(
    provider: str = "deterministic",
    model_name: str = "deterministic-v1",
    ollama_base_url: str = "http://localhost:11434",
    openai_api_base: str = "https://api.openai.com/v1",
    openai_api_key: str = "",
) -> BaseLLMClient:
    """Factory for modular LLM clients."""
    if provider == "ollama":
        return OllamaLLMClient(model_name=model_name, base_url=ollama_base_url)
    if provider == "openai_compatible":
        return OpenAICompatibleLLMClient(
            model_name=model_name, api_base=openai_api_base, api_key=openai_api_key
        )
    return DeterministicLLMClient(model_name=model_name)
