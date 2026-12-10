"""Runs the 34 fixed test cases and writes reproducible JSONL evaluation logs."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.conversation_manager import ConversationManager
from agent.llm_client import BaseLLMClient, create_llm_client
from config import get_settings
from database.database import DatabaseManager
from evaluation.logger import EvaluationLogger
from evaluation.metrics import compute_metrics


def run_evaluation(
    llm_client: BaseLLMClient,
    prompt_path: Path,
    prompt_version: str = "v2",
    prompt_mode: str = "few_shot",
    short_term_strategy: str = "sliding_window",
    enable_cache: bool = True,
    log_path: Path | None = None,
) -> dict[str, Any]:
    """Execute all fixed test cases and return metrics + per-case results."""
    base_dir = Path(__file__).resolve().parents[1]
    cases = json.loads((base_dir / "evaluation" / "test_cases.json").read_text(encoding="utf-8"))
    system_prompt = prompt_path.read_text(encoding="utf-8")
    logger = EvaluationLogger(log_path) if log_path else None

    records: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as tmp_dir:
        for case in cases:
            db = DatabaseManager(Path(tmp_dir) / f"{case['test_id']}.db")
            db.init_schema()
            db.seed_synthetic_data()
            mgr = ConversationManager(
                db=db,
                llm_client=llm_client,
                system_prompt=system_prompt,
                prompt_mode=prompt_mode,
                short_term_strategy=short_term_strategy,
                enable_cache=enable_cache,
            )

            all_tools: list[str] = []
            in_tok = 0
            out_tok = 0
            lat = 0.0
            last_res: dict[str, Any] = {}

            for turn in case["turns"]:
                last_res = mgr.handle_turn(
                    session_id=case["session_id"],
                    customer_id=case["customer_id"],
                    account_id=case["account_id"],
                    user_message=turn,
                    session_date=case.get("session_date", "2026-12-09"),
                    simulate_backend_failure=bool(case.get("simulate_backend_failure", False)),
                )
                all_tools.extend(tc["tool_name"] for tc in last_res.get("tool_calls", []))
                in_tok += last_res["tokens"]["input"]
                out_tok += last_res["tokens"]["output"]
                lat += last_res["latency_ms"]

            intent_match = last_res["intent"]["intent"] == case["expected_intent"]
            status_match = last_res["task_status"] == case["expected_status"]
            tool_match = all(t in all_tools for t in case["expected_tools"])
            reply_match = all(
                s.lower() in last_res["reply"].lower() for s in case["expected_reply_contains"]
            )
            passed = intent_match and status_match and tool_match and reply_match

            if logger:
                logger.log_record(
                    test_id=case["test_id"],
                    session_id=case["session_id"],
                    model_id=llm_client.model_name,
                    prompt_version=prompt_version,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    tool_name=all_tools[-1] if all_tools else None,
                    tool_args={"account_id": case["account_id"]},
                    tool_result_status=last_res["task_status"],
                    latency_ms=round(lat, 3),
                    error_info=None if passed else f"Expected {case['expected_status']}, got {last_res['task_status']}",
                    outcome="PASS" if passed else "FAIL",
                )

            records.append(
                {
                    "test_id": case["test_id"],
                    "category": case["category"],
                    "intent_match": intent_match,
                    "schema_valid": bool(last_res["schema_valid"]),
                    "tool_match": tool_match,
                    "passed": passed,
                    "input_tokens": in_tok,
                    "output_tokens": out_tok,
                    "latency_ms": round(lat, 3),
                }
            )

    summary = compute_metrics(records)
    return {"model": llm_client.model_name, "prompt_version": prompt_version, "summary": summary}


if __name__ == "__main__":
    settings = get_settings()
    if settings.log_path.exists():
        settings.log_path.unlink()
    client = create_llm_client(
        provider=settings.llm_provider,
        model_name=settings.model_name,
        ollama_base_url=settings.ollama_base_url,
        openai_api_base=settings.openai_api_base,
        openai_api_key=settings.openai_api_key,
    )
    report = run_evaluation(
        llm_client=client,
        prompt_path=settings.prompt_path,
        prompt_version="v2",
        log_path=settings.log_path,
    )
    print(json.dumps(report, indent=2))
