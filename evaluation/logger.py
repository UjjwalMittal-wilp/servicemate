"""Reproducible JSONL evaluation logger (excludes personal data)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from memory.privacy import redact_personal_data


class EvaluationLogger:
    """Appends structured evaluation records to a JSONL file without personal data."""

    def __init__(self, log_path: str | Path):
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def log_record(
        self,
        test_id: str,
        session_id: str,
        model_id: str,
        prompt_version: str,
        input_tokens: int,
        output_tokens: int,
        tool_name: str | None,
        tool_args: dict[str, Any] | None,
        tool_result_status: str | None,
        latency_ms: float,
        error_info: str | None,
        outcome: str,
    ) -> None:
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "test_id": test_id,
            "session_id": session_id,
            "model_id": model_id,
            "prompt_version": prompt_version,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "tool_name": tool_name,
            "tool_args": redact_personal_data(tool_args or {}),
            "tool_result_status": tool_result_status,
            "latency_ms": latency_ms,
            "error_info": redact_personal_data(error_info) if error_info else None,
            "outcome": outcome,
        }
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
