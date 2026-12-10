"""Tests for Shared Family Account (V33) isolation, authorization, and log redaction."""

from __future__ import annotations

import pytest

from memory.privacy import redact_personal_data
from tools.bill_tools import check_bill
from tools.meter_tools import submit_meter_reading


def test_shared_account_accessible_to_rahul_and_priya(memory):
    rahul_shared = memory.get_shared_memory("CUST_RAHUL", "AC101")
    priya_shared = memory.get_shared_memory("CUST_PRIYA", "AC101")
    assert rahul_shared == priya_shared
    assert rahul_shared["service_address"] == "42 Lotus Residency, Sector 14, Bengaluru"


def test_private_memory_strictly_isolated_between_rahul_and_priya(memory):
    memory.set_private_memory("CUST_RAHUL", "preferred_contact", "SMS after 6 PM", consent_given=True)
    memory.set_private_memory("CUST_PRIYA", "preferred_contact", "Email morning only", consent_given=True)

    rahul_priv = memory.get_private_memory("CUST_RAHUL")
    priya_priv = memory.get_private_memory("CUST_PRIYA")

    assert rahul_priv == {"preferred_contact": "SMS after 6 PM"}
    assert priya_priv == {"preferred_contact": "Email morning only"}
    assert "Email morning only" not in str(rahul_priv)
    assert "SMS after 6 PM" not in str(priya_priv)


def test_private_history_isolated_between_family_members(memory):
    memory.add_private_history("CUST_RAHUL", "AC101", "S1", "2026-12-01", "check_bill", "Rahul checked Nov bill")
    memory.add_private_history("CUST_PRIYA", "AC101", "S2", "2026-12-02", "check_outage", "Priya checked outage")

    rahul_hist = memory.get_private_history("CUST_RAHUL")
    priya_hist = memory.get_private_history("CUST_PRIYA")

    assert len(rahul_hist) == 1
    assert rahul_hist[0]["summary"] == "Rahul checked Nov bill"
    assert len(priya_hist) == 1
    assert priya_hist[0]["summary"] == "Priya checked outage"


def test_unauthorized_account_access_blocked_and_audited(db, auth, memory):
    # Rahul tries to access Ananya's AC202
    with pytest.raises(PermissionError):
        memory.get_shared_memory("CUST_RAHUL", "AC202")

    bill_res = check_bill(db, auth, "CUST_RAHUL", "AC202", "2026-11")
    assert bill_res.success is False
    assert bill_res.error_code == "UNAUTHORIZED"

    # Read-only family member Vikram cannot submit meter readings on AC101
    submit_res = submit_meter_reading(db, auth, "CUST_VIKRAM", "AC101", 4920.0, "CONF-VIK-1", confirmed=True)
    assert submit_res.success is False
    assert submit_res.error_code == "UNAUTHORIZED"

    events = auth.get_audit_events(limit=10)
    deny_events = [e for e in events if e["decision"] == "DENY"]
    assert len(deny_events) >= 3


def test_pii_redaction_strips_personal_data_from_logs():
    raw = {
        "customer_name": "Rahul",
        "service_address": "42 Lotus Residency, Sector 14, Bengaluru",
        "note": "Priya called about 42 Lotus Residency",
    }
    redacted = redact_personal_data(raw)
    assert redacted["customer_name"] == "[REDACTED]"
    assert redacted["service_address"] == "[REDACTED]"
    assert "Priya" not in redacted["note"]
    assert "Lotus Residency" not in redacted["note"]
