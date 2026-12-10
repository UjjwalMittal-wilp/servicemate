"""Automated pytest runner for all 34 fixed synthetic test cases in evaluation/test_cases.json."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent.conversation_manager import ConversationManager
from agent.llm_client import DeterministicLLMClient
from database.database import DatabaseManager

TEST_CASES_PATH = Path(__file__).resolve().parents[1] / "evaluation" / "test_cases.json"
TEST_CASES = json.loads(TEST_CASES_PATH.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", TEST_CASES, ids=[c["test_id"] for c in TEST_CASES])
def test_fixed_evaluation_case(case: dict, tmp_path: Path):
    """Execute each fixed synthetic test case against an isolated seeded SQLite DB."""
    db = DatabaseManager(tmp_path / f"{case['test_id']}.db")
    db.init_schema()
    db.seed_synthetic_data()
    prompt = (Path(__file__).resolve().parents[1] / "prompts" / "system_prompt.txt").read_text(encoding="utf-8")
    mgr = ConversationManager(db=db, llm_client=DeterministicLLMClient(), system_prompt=prompt)

    all_tools: list[str] = []
    last_res: dict = {}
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

    assert last_res["intent"]["intent"] == case["expected_intent"]
    assert last_res["task_status"] == case["expected_status"]
    for expected_tool in case["expected_tools"]:
        assert expected_tool in all_tools
    for expected_substr in case["expected_reply_contains"]:
        assert expected_substr.lower() in last_res["reply"].lower()
