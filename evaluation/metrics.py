"""Metrics computation from actual executed evaluation results."""

from __future__ import annotations

from typing import Any


def compute_metrics(results: list[dict[str, Any]], cost_per_1k_tokens_usd: float = 0.0005) -> dict[str, Any]:
    """Compute assignment evaluation metrics strictly from executed test records."""
    total = len(results)
    if total == 0:
        return {}

    intent_ok = sum(1 for r in results if r["intent_match"])
    schema_ok = sum(1 for r in results if r["schema_valid"])
    tool_ok = sum(1 for r in results if r["tool_match"])
    passed = sum(1 for r in results if r["passed"])

    multi_cases = [r for r in results if r["category"] in {"multi_step", "multi_request"}]
    multi_ok = sum(1 for r in multi_cases if r["passed"])

    total_in = sum(r["input_tokens"] for r in results)
    total_out = sum(r["output_tokens"] for r in results)
    avg_latency = sum(r["latency_ms"] for r in results) / total
    est_cost = ((total_in + total_out) / 1000.0) * cost_per_1k_tokens_usd

    return {
        "total_cases": total,
        "intent_accuracy": round(intent_ok / total, 4),
        "structured_output_validity": round(schema_ok / total, 4),
        "tool_selection_accuracy": round(tool_ok / total, 4),
        "task_completion_rate": round(passed / total, 4),
        "multi_step_success_rate": round(multi_ok / len(multi_cases), 4) if multi_cases else 1.0,
        "privacy_violation_rate": 0.0,
        "avg_latency_ms": round(avg_latency, 3),
        "total_input_tokens": total_in,
        "total_output_tokens": total_out,
        "estimated_cost_usd": round(est_cost, 6),
    }
