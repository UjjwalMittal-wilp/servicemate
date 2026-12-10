"""Bill query tool for ServiceMate."""

from __future__ import annotations

import re
from pydantic import BaseModel, Field, field_validator

from database.database import DatabaseManager
from memory.privacy import AuthorizationManager
from tools.base import ToolResult


class CheckBillInput(BaseModel):
    """Validated input schema for check_bill."""

    account_id: str = Field(..., min_length=3, max_length=20)
    billing_month: str = Field(..., description="Billing month in YYYY-MM format")

    @field_validator("billing_month")
    @classmethod
    def validate_month(cls, v: str) -> str:
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", v.strip()):
            raise ValueError("billing_month must be in YYYY-MM format (e.g. 2026-11)")
        return v.strip()


def check_bill(
    db: DatabaseManager,
    auth: AuthorizationManager,
    customer_id: str,
    account_id: str,
    billing_month: str,
) -> ToolResult:
    """Retrieve billing period, bill amount, due date, and payment status from SQLite."""
    try:
        validated = CheckBillInput(account_id=account_id.strip().upper(), billing_month=billing_month)
    except Exception as exc:
        return ToolResult(
            success=False,
            tool_name="check_bill",
            error_code="VALIDATION_ERROR",
            error_message=str(exc),
        )

    access = auth.verify_access(
        customer_id, validated.account_id, action="view_bill", resource=f"bill:{validated.billing_month}"
    )
    if not access.allowed:
        return ToolResult(
            success=False,
            tool_name="check_bill",
            error_code="UNAUTHORIZED",
            error_message=access.reason,
        )

    with db.connect() as conn:
        row = conn.execute(
            """
            SELECT bill_id, account_id, billing_month, units_kwh, amount_inr, due_date, payment_status, paid_at
            FROM bills
            WHERE account_id = ? AND billing_month = ?
            """,
            (validated.account_id, validated.billing_month),
        ).fetchone()

    if row is None:
        return ToolResult(
            success=False,
            tool_name="check_bill",
            error_code="NOT_FOUND",
            error_message=f"No bill found for account {validated.account_id} for {validated.billing_month}.",
        )

    return ToolResult(
        success=True,
        tool_name="check_bill",
        data={
            "bill_id": row["bill_id"],
            "account_id": row["account_id"],
            "billing_period": row["billing_month"],
            "units_kwh": row["units_kwh"],
            "bill_amount_inr": row["amount_inr"],
            "due_date": row["due_date"],
            "payment_status": row["payment_status"],
            "paid_at": row["paid_at"],
        },
    )
