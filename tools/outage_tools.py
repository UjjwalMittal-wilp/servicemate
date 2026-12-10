"""Outage status tool for ServiceMate."""

from __future__ import annotations

from pydantic import BaseModel, Field

from database.database import DatabaseManager
from tools.base import ToolResult


class CheckOutageInput(BaseModel):
    """Validated input schema for check_outage."""

    area_code: str = Field(..., min_length=3, max_length=40)


def check_outage(db: DatabaseManager, area_code: str) -> ToolResult:
    """Check electricity outage status by area_code or area_name."""
    try:
        validated = CheckOutageInput(area_code=area_code.strip())
    except Exception as exc:
        return ToolResult(
            success=False,
            tool_name="check_outage",
            error_code="VALIDATION_ERROR",
            error_message=str(exc),
        )

    query = validated.area_code.upper()
    with db.connect() as conn:
        row = conn.execute(
            """
            SELECT outage_id, area_code, area_name, status, reason, reported_at, estimated_restoration
            FROM outages
            WHERE UPPER(area_code) = ? OR UPPER(area_name) LIKE ?
            ORDER BY reported_at DESC
            LIMIT 1
            """,
            (query, f"%{query}%"),
        ).fetchone()

    if row is None:
        return ToolResult(
            success=True,
            tool_name="check_outage",
            data={
                "area_code": validated.area_code,
                "outage_status": "NO_REPORTED_OUTAGE",
                "affected_area": validated.area_code,
                "estimated_restoration": None,
            },
        )

    return ToolResult(
        success=True,
        tool_name="check_outage",
        data={
            "outage_id": row["outage_id"],
            "area_code": row["area_code"],
            "affected_area": row["area_name"],
            "outage_status": row["status"],
            "reason": row["reason"],
            "reported_at": row["reported_at"],
            "estimated_restoration": row["estimated_restoration"],
        },
    )
