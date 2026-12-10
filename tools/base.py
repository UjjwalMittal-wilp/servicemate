"""Shared tool schemas, structured results, and safe retry execution."""

from __future__ import annotations

import time
from typing import Any, Callable
from pydantic import BaseModel, Field


class ToolResult(BaseModel):
    """Structured result returned by every ServiceMate tool."""

    success: bool
    tool_name: str
    data: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None
    idempotent_replay: bool = False


def execute_with_retry(
    fn: Callable[[], ToolResult],
    max_retries: int = 2,
    backoff_seconds: float = 0.05,
) -> ToolResult:
    """Execute a tool callable with bounded retries on transient BACKEND_ERROR."""
    attempts = 0
    last_result: ToolResult | None = None
    while attempts <= max_retries:
        result = fn()
        if result.success or result.error_code != "BACKEND_ERROR":
            return result
        last_result = result
        attempts += 1
        if attempts <= max_retries:
            time.sleep(backoff_seconds)
    assert last_result is not None
    return last_result
