"""Unit tests for electricity service tools, validation, business rules, and idempotency."""

from __future__ import annotations

from tools.base import ToolResult, execute_with_retry
from tools.bill_tools import check_bill
from tools.meter_tools import get_meter_reading, submit_meter_reading
from tools.outage_tools import check_outage


def test_check_bill_success_for_family_members(db, auth):
    res_rahul = check_bill(db, auth, "CUST_RAHUL", "AC101", "2026-11")
    res_priya = check_bill(db, auth, "CUST_PRIYA", "AC101", "2026-11")
    assert res_rahul.success is True
    assert res_priya.success is True
    assert res_rahul.data["bill_amount_inr"] == 2790.0
    assert res_rahul.data["payment_status"] == "UNPAID"


def test_check_bill_invalid_month_rejected(db, auth):
    res = check_bill(db, auth, "CUST_RAHUL", "AC101", "November-2026")
    assert res.success is False
    assert res.error_code == "VALIDATION_ERROR"


def test_check_outage_active_and_no_outage(db):
    res_active = check_outage(db, "AREA_BLR_14")
    assert res_active.success is True
    assert res_active.data["outage_status"] == "ACTIVE"

    res_none = check_outage(db, "AREA_BLR_99")
    assert res_none.success is True
    assert res_none.data["outage_status"] == "NO_REPORTED_OUTAGE"


def test_get_meter_reading_returns_latest_and_history(db, auth):
    res = get_meter_reading(db, auth, "CUST_RAHUL", "AC101")
    assert res.success is True
    assert res.data["previous_reading_kwh"] == 4862.0
    assert len(res.data["history"]) >= 2


def test_submit_meter_reading_requires_confirmation(db, auth):
    res = submit_meter_reading(db, auth, "CUST_RAHUL", "AC101", 4950.0, "CONF-001", confirmed=False)
    assert res.success is False
    assert res.error_code == "CONFIRMATION_REQUIRED"


def test_submit_meter_reading_rejects_negative_and_lower(db, auth):
    res_neg = submit_meter_reading(db, auth, "CUST_RAHUL", "AC101", -10.0, "CONF-002", confirmed=True)
    assert res_neg.success is False
    assert res_neg.error_code == "VALIDATION_ERROR"

    res_low = submit_meter_reading(db, auth, "CUST_RAHUL", "AC101", 4500.0, "CONF-003", confirmed=True)
    assert res_low.success is False
    assert res_low.error_code == "BUSINESS_RULE_VIOLATION"


def test_submit_meter_reading_rejects_extreme_jump(db, auth):
    res = submit_meter_reading(db, auth, "CUST_RAHUL", "AC101", 15000.0, "CONF-004", confirmed=True)
    assert res.success is False
    assert res.error_code == "BUSINESS_RULE_VIOLATION"


def test_submit_meter_reading_persists_and_is_idempotent(db, auth):
    res1 = submit_meter_reading(db, auth, "CUST_RAHUL", "AC101", 4950.0, "CONF-IDEM-1", confirmed=True)
    assert res1.success is True
    assert res1.idempotent_replay is False

    # Replay with the same confirmation_id must NOT insert a duplicate row
    res2 = submit_meter_reading(db, auth, "CUST_RAHUL", "AC101", 4950.0, "CONF-IDEM-1", confirmed=True)
    assert res2.success is True
    assert res2.idempotent_replay is True
    assert res2.data["reading_id"] == res1.data["reading_id"]

    with db.connect() as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM meter_readings WHERE confirmation_id = ?", ("CONF-IDEM-1",)
        ).fetchone()[0]
    assert count == 1


def test_execute_with_retry_handles_transient_backend_error():
    calls = {"n": 0}

    def flaky() -> ToolResult:
        calls["n"] += 1
        if calls["n"] < 3:
            return ToolResult(success=False, tool_name="check_bill", error_code="BACKEND_ERROR", error_message="err")
        return ToolResult(success=True, tool_name="check_bill", data={"ok": True})

    res = execute_with_retry(flaky, max_retries=2, backoff_seconds=0.001)
    assert res.success is True
    assert calls["n"] == 3
