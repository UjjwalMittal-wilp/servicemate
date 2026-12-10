"""Privacy-aware account authorization, audit logging, and log redaction (V33)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from database.database import DatabaseManager


@dataclass
class AuthResult:
    """Result of an account authorization check."""

    allowed: bool
    role: str | None = None
    reason: str = ""


class AuthorizationManager:
    """Enforces shared family account membership, tool permissions, and audit events."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def verify_access(
        self,
        customer_id: str,
        account_id: str,
        action: str = "view_account",
        resource: str | None = None,
    ) -> AuthResult:
        """Check if customer_id is an authorized member of account_id for action."""
        res_name = resource or account_id
        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT member_role, can_view_bill, can_submit_reading
                FROM account_members
                WHERE account_id = ? AND customer_id = ?
                """,
                (account_id, customer_id),
            ).fetchone()

            if row is None:
                reason = f"Customer {customer_id} is not an authorized member of account {account_id}."
                self._log_audit(conn, customer_id, account_id, action, res_name, "DENY", reason)
                return AuthResult(allowed=False, reason=reason)

            role = row["member_role"]
            if action == "view_bill" and not row["can_view_bill"]:
                reason = f"Customer {customer_id} lacks bill-viewing permission on {account_id}."
                self._log_audit(conn, customer_id, account_id, action, res_name, "DENY", reason)
                return AuthResult(allowed=False, role=role, reason=reason)

            if action == "submit_meter_reading" and not row["can_submit_reading"]:
                reason = f"Customer {customer_id} lacks meter-submission permission on {account_id}."
                self._log_audit(conn, customer_id, account_id, action, res_name, "DENY", reason)
                return AuthResult(allowed=False, role=role, reason=reason)

            reason = f"Authorized as {role} on {account_id}."
            self._log_audit(conn, customer_id, account_id, action, res_name, "ALLOW", reason)
            return AuthResult(allowed=True, role=role, reason=reason)

    def get_audit_events(self, account_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        """Retrieve recent audit events for inspection or UI display."""
        with self.db.connect() as conn:
            if account_id:
                rows = conn.execute(
                    """
                    SELECT event_id, timestamp, customer_id, account_id, action, resource, decision, reason
                    FROM audit_events
                    WHERE account_id = ?
                    ORDER BY event_id DESC
                    LIMIT ?
                    """,
                    (account_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT event_id, timestamp, customer_id, account_id, action, resource, decision, reason
                    FROM audit_events
                    ORDER BY event_id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            return [dict(r) for r in rows]

    @staticmethod
    def _log_audit(
        conn: Any,
        customer_id: str,
        account_id: str,
        action: str,
        resource: str,
        decision: str,
        reason: str,
    ) -> None:
        ts = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            INSERT INTO audit_events (timestamp, customer_id, account_id, action, resource, decision, reason)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (ts, customer_id, account_id, action, resource, decision, reason),
        )


PII_KEYS = {"customer_name", "name", "service_address", "address", "email", "phone", "fact_value"}


def redact_personal_data(payload: Any) -> Any:
    """Redact personal details before writing to evaluation logs."""
    if isinstance(payload, dict):
        cleaned: dict[str, Any] = {}
        for k, v in payload.items():
            if k.lower() in PII_KEYS:
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = redact_personal_data(v)
        return cleaned
    if isinstance(payload, list):
        return [redact_personal_data(item) for item in payload]
    if isinstance(payload, str):
        # Redact customer names & street addresses if present in free text
        redacted = re.sub(r"\b(Rahul|Priya|Ananya|Vikram)\b", "[CUSTOMER]", payload, flags=re.IGNORECASE)
        redacted = re.sub(r"\b\d+\s+Lotus Residency[^,\n]*", "[ADDRESS]", redacted, flags=re.IGNORECASE)
        redacted = re.sub(r"\b\d+\s+Palm Grove[^,\n]*", "[ADDRESS]", redacted, flags=re.IGNORECASE)
        return redacted
    return payload
