"""Tests for ReAct loop, output validation/recovery, baseline comparison, and FastAPI endpoints."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from agent.intent_extractor import ExtractedIntent
from agent.output_validator import OutputValidator
from agent.react_loop import BaselineSingleShotAgent, ReActAgent


def test_output_validator_recovers_fenced_json_and_fixes_rules():
    validator = OutputValidator()
    raw = """Here is the JSON:
```json
{
  "intent": "submit_meter_reading",
  "meter_reading": 4950,
  "requires_confirmation": false,
  "tool_name": "wrong_tool"
}
```"""
    res = validator.validate_and_recover(raw, default_account_id="AC101")
    assert res.recovered is True
    assert res.intent_obj is not None
    assert res.intent_obj.account_id == "AC101"
    assert res.intent_obj.tool_name == "submit_meter_reading"
    assert res.intent_obj.requires_confirmation is True


def test_output_validator_handles_unparseable_json_safely():
    validator = OutputValidator()
    res = validator.validate_and_recover("not valid json at all")
    assert res.valid is False
    assert res.intent_obj is not None
    assert res.intent_obj.intent == "out_of_scope"


def test_react_vs_baseline_on_multi_query(db, auth):
    intent = ExtractedIntent(
        intent="multi_query",
        secondary_intent="check_outage",
        account_id="AC101",
        billing_month="2026-11",
        area_code="AREA_BLR_14",
        tool_name="check_bill",
    )
    react_res = ReActAgent(db, auth).run(intent, "CUST_RAHUL", "AC101")
    base_res = BaselineSingleShotAgent(db, auth).run(intent, "CUST_RAHUL", "AC101")

    assert react_res.status == "COMPLETED"
    assert len(react_res.tool_calls) == 2
    assert base_res.status == "FAILED"


def test_fastapi_endpoints_smoke():
    from api import ChatRequest, chat, get_memory, health

    h = health()
    assert h["status"] == "ok"
    assert h["variant"] == "V33"

    c = chat(
        ChatRequest(
            session_id="API-SMOKE-1",
            customer_id="CUST_RAHUL",
            account_id="AC101",
            message="Check my November 2026 bill for AC101",
        )
    )
    assert "2790.00" in c["reply"]

    with pytest.raises(HTTPException) as exc_info:
        get_memory("CUST_RAHUL", "AC202")
    assert exc_info.value.status_code == 403
