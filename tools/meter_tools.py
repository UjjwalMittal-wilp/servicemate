"""Meter reading query and submission tools for ServiceMate."""

from __future__ import annotations

from datetime import datetime, timezone
from pydantic import BaseModel, Field

from database.database import DatabaseManager
from memory.privacy import AuthorizationManager
from tools.base import ToolResult

MAX_SINGLE_CYCLE_JUMP_KWH = 5000.0


class GetMeterReadingInput(BaseModel):
    """Validated input schema for get_meter_reading."""

    account_id: str = Field(..., min_length=3, max_length=20)


class SubmitMeterReadingInput(BaseModel):
    """Validated input schema for submit_meter_reading."""

    account_id: str = Field(..., min_length=3, max_length=20)
    reading: float = Field(..., description="New meter reading in kWh")
    confirmation_id: str = Field(..., min_length=4, max_length=64)


def get_meter_reading(
    db: DatabaseManager,
    auth: AuthorizationManager,
    customer_id: str,
    account_id: str,
) -> ToolResult:
    """Retrieve the latest meter reading and recent reading history for an account."""
    try:
        validated = GetMeterReadingInput(account_id=account_id.strip().upper())
    except Exception as exc:
        return ToolResult(
            success=False,
            tool_name="get_meter_reading",
            error_code="VALIDATION_ERROR",
            error_message=str(exc),
        )

    access = auth.verify_access(
        customer_id, validated.account_id, action="view_meter_reading", resource="meter_readings"
    )
    if not access.allowed:
        return ToolResult(
            success=False,
            tool_name="get_meter_reading",
            error_code="UNAUTHORIZED",
            error_message=access.reason,
        )

    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT reading_id, account_id, reading_kwh, reading_date, submitted_by, source, confirmation_id
            FROM meter_readings
            WHERE account_id = ?
            ORDER BY reading_id DESC
            LIMIT 5
            """,
            (validated.account_id,),
        ).fetchall()

    if not rows:
        return ToolResult(
            success=False,
            tool_name="get_meter_reading",
            error_code="NOT_FOUND",
            error_message=f"No meter readings found for account {validated.account_id}.",
        )

    latest = rows[0]
    history = [
        {
            "reading_kwh": r["reading_kwh"],
            "reading_date": r["reading_date"],
            "source": r["source"],
        }
        for r in rows
    ]
    return ToolResult(
        success=True,
        tool_name="get_meter_reading",
        data={
            "account_id": validated.account_id,
            "previous_reading_kwh": latest["reading_kwh"],
            "reading_date": latest["reading_date"],
            "history": history,
        },
    )


def submit_meter_reading(
    db: DatabaseManager,
    auth: AuthorizationManager,
    customer_id: str,
    account_id: str,
    reading: float,
    confirmation_id: str,
    confirmed: bool = False,
) -> ToolResult:
    """Validate and persist a new meter reading with explicit confirmation and idempotency."""
    if not confirmed:
        return ToolResult(
            success=False,
            tool_name="submit_meter_reading",
            error_code="CONFIRMATION_REQUIRED",
            error_message="Explicit customer confirmation is required before submitting a meter reading.",
        )

    try:
        validated = SubmitMeterReadingInput(
            account_id=account_id.strip().upper(),
            reading=float(reading),
            confirmation_id=confirmation_id.strip(),
        )
    except Exception as exc:
        return ToolResult(
            success=False,
            tool_name="submit_meter_reading",
            error_code="VALIDATION_ERROR",
            error_message=str(exc),
        )

    if validated.reading <= 0:
        return ToolResult(
            success=False,
            tool_name="submit_meter_reading",
            error_code="VALIDATION_ERROR",
            error_message="Meter reading must be a positive number greater than zero.",
        )

    access = auth.verify_access(
        customer_id,
        validated.account_id,
        action="submit_meter_reading",
        resource=f"meter_reading:{validated.confirmation_id}",
    )
    if not access.allowed:
        return ToolResult(
            success=False,
            tool_name="submit_meter_reading",
            error_code="UNAUTHORIZED",
            error_message=access.reason,
        )

    with db.connect() as conn:
        # Idempotency check: prevent duplicate submission for the same confirmation_id
        existing = conn.execute(
            """
            SELECT reading_id, account_id, reading_kwh, reading_date, confirmation_id
            FROM meter_readings
            WHERE confirmation_id = ?
            """,
            (validated.confirmation_id,),
        ).fetchone()
        if existing is not None:
            return ToolResult(
                success=True,
                tool_name="submit_meter_reading",
                idempotent_replay=True,
                data={
                    "reading_id": existing["reading_id"],
                    "account_id": existing["account_id"],
                    "reading_kwh": existing["reading_kwh"],
                    "reading_date": existing["reading_date"],
                    "confirmation_id": existing["confirmation_id"],
                    "status": "ALREADY_RECORDED",
                },
            )

        # Business rule: compare against latest reading
        latest = conn.execute(
            """
            SELECT reading_kwh FROM meter_readings
            WHERE account_id = ?
            ORDER BY reading_id DESC
            LIMIT 1
            """,
            (validated.account_id,),
        ).fetchone()
        if latest is not None:
            prev_val = float(latest["reading_kwh"])
            if validated.reading < prev_val:
                return ToolResult(
                    success=False,
                    tool_name="submit_meter_reading",
                    error_code="BUSINESS_RULE_VIOLATION",
                    error_message=(
                        f"New reading ({validated.reading} kWh) cannot be lower than "
                        f"previous reading ({prev_val} kWh)."
                    ),
                )
            if (validated.reading - prev_val) > MAX_SINGLE_CYCLE_JUMP_KWH:
                return ToolResult(
                    success=False,
                    tool_name="submit_meter_reading",
                    error_code="BUSINESS_RULE_VIOLATION",
                    error_message=(
                        f"Reading jump of {validated.reading - prev_val:.1f} kWh exceeds "
                        f"single-cycle limit ({MAX_SINGLE_CYCLE_JUMP_KWH} kWh). Manual inspection required."
                    ),
                )

        now_iso = datetime.now(timezone.utc).isoformat()
        today_str = now_iso[:10]
        cur = conn.execute(
            """
            INSERT INTO meter_readings
                (account_id, reading_kwh, reading_date, submitted_by, source, confirmation_id, created_at)
            VALUES (?, ?, ?, ?, 'CUSTOMER_PORTAL', ?, ?)
            """,
            (
                validated.account_id,
                validated.reading,
                today_str,
                customer_id,
                validated.confirmation_id,
                now_iso,
            ),
        )
        reading_id = cur.lastrowid

    return ToolResult(
        success=True,
        tool_name="submit_meter_reading",
        data={
            "reading_id": reading_id,
            "account_id": validated.account_id,
            "reading_kwh": validated.reading,
            "reading_date": today_str,
            "confirmation_id": validated.confirmation_id,
            "status": "RECORDED",
        },
    )
