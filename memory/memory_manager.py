"""Shared and private memory manager + short-term strategies + token budgeter (V33)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from database.database import DatabaseManager
from memory.privacy import AuthorizationManager


def estimate_tokens(text: str) -> int:
    """Deterministic token estimator (~4 chars per token, minimum 1 for non-empty)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


class MemoryManager:
    """Manages shared account memory, private customer memory, private history, and context budgeting."""

    def __init__(self, db: DatabaseManager, auth: AuthorizationManager):
        self.db = db
        self.auth = auth

    # ------------------------------------------------------------------
    # Shared Account Memory (scoped to account_id, authorized members only)
    # ------------------------------------------------------------------
    def get_shared_memory(self, customer_id: str, account_id: str) -> dict[str, str]:
        """Return shared account facts if customer_id is an authorized member."""
        check = self.auth.verify_access(customer_id, account_id, action="read_shared_memory")
        if not check.allowed:
            raise PermissionError(check.reason)
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT fact_key, fact_value FROM shared_memory WHERE account_id = ? ORDER BY fact_key",
                (account_id,),
            ).fetchall()
            return {r["fact_key"]: r["fact_value"] for r in rows}

    def set_shared_memory(self, customer_id: str, account_id: str, fact_key: str, fact_value: str) -> None:
        """Upsert a shared account fact if customer_id is an authorized member."""
        check = self.auth.verify_access(customer_id, account_id, action="write_shared_memory")
        if not check.allowed:
            raise PermissionError(check.reason)
        now = datetime.now(timezone.utc).isoformat()
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO shared_memory (account_id, fact_key, fact_value, updated_by, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(account_id, fact_key) DO UPDATE SET
                    fact_value = excluded.fact_value,
                    updated_by = excluded.updated_by,
                    updated_at = excluded.updated_at
                """,
                (account_id, fact_key, fact_value, customer_id, now),
            )

    # ------------------------------------------------------------------
    # Private Customer Memory (strictly isolated to customer_id)
    # ------------------------------------------------------------------
    def get_private_memory(self, customer_id: str) -> dict[str, str]:
        """Retrieve private facts strictly for customer_id."""
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT fact_key, fact_value FROM private_memory WHERE customer_id = ? ORDER BY fact_key",
                (customer_id,),
            ).fetchall()
            return {r["fact_key"]: r["fact_value"] for r in rows}

    def set_private_memory(
        self,
        customer_id: str,
        fact_key: str,
        fact_value: str,
        consent_given: bool = False,
    ) -> bool:
        """Store or update a private customer fact ONLY when explicit consent is given."""
        if not consent_given:
            return False
        now = datetime.now(timezone.utc).isoformat()
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO private_memory (customer_id, fact_key, fact_value, consent_given, updated_at)
                VALUES (?, ?, ?, 1, ?)
                ON CONFLICT(customer_id, fact_key) DO UPDATE SET
                    fact_value = excluded.fact_value,
                    consent_given = 1,
                    updated_at = excluded.updated_at
                """,
                (customer_id, fact_key, fact_value, now),
            )
        return True

    def forget_private_fact(self, customer_id: str, fact_key_or_value: str) -> int:
        """Delete a private fact everywhere it exists for customer_id (memory + history + saved state)."""
        needle = fact_key_or_value.strip().lower()
        removed = 0
        with self.db.connect() as conn:
            # 1. Remove from private_memory (matching key or value)
            rows = conn.execute(
                "SELECT memory_id, fact_key, fact_value FROM private_memory WHERE customer_id = ?",
                (customer_id,),
            ).fetchall()
            for r in rows:
                if needle in r["fact_key"].lower() or needle in r["fact_value"].lower():
                    conn.execute("DELETE FROM private_memory WHERE memory_id = ?", (r["memory_id"],))
                    removed += 1

            # 2. Scrub matching entries from private_history
            hist_rows = conn.execute(
                "SELECT history_id, summary FROM private_history WHERE customer_id = ?",
                (customer_id,),
            ).fetchall()
            for h in hist_rows:
                if needle in h["summary"].lower():
                    conn.execute("DELETE FROM private_history WHERE history_id = ?", (h["history_id"],))
                    removed += 1

            # 3. Scrub from persisted conversation_states for this customer
            state_rows = conn.execute(
                "SELECT session_id, state_json FROM conversation_states WHERE customer_id = ?",
                (customer_id,),
            ).fetchall()
            for s in state_rows:
                if needle in s["state_json"].lower():
                    state_dict = json.loads(s["state_json"])
                    if "short_term_history" in state_dict:
                        state_dict["short_term_history"] = [
                            m for m in state_dict["short_term_history"]
                            if needle not in str(m).lower()
                        ]
                    conn.execute(
                        "UPDATE conversation_states SET state_json = ? WHERE session_id = ?",
                        (json.dumps(state_dict), s["session_id"]),
                    )
                    removed += 1
        return removed

    # ------------------------------------------------------------------
    # Private Customer History (strictly isolated to customer_id)
    # ------------------------------------------------------------------
    def add_private_history(
        self,
        customer_id: str,
        account_id: str,
        session_id: str,
        session_date: str,
        intent: str,
        summary: str,
    ) -> None:
        """Record an interaction summary in the customer's private history."""
        now = datetime.now(timezone.utc).isoformat()
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO private_history (customer_id, account_id, session_id, session_date, intent, summary, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (customer_id, account_id, session_id, session_date, intent, summary, now),
            )

    def get_private_history(self, customer_id: str, limit: int = 5) -> list[dict[str, Any]]:
        """Retrieve private interaction history strictly for customer_id."""
        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT history_id, account_id, session_id, session_date, intent, summary, created_at
                FROM private_history
                WHERE customer_id = ?
                ORDER BY history_id DESC
                LIMIT ?
                """,
                (customer_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def describe_remembered_facts(self, customer_id: str, account_id: str) -> dict[str, Any]:
        """Truthfully report what ServiceMate remembers for this customer and their authorized account."""
        shared = self.get_shared_memory(customer_id, account_id)
        private = self.get_private_memory(customer_id)
        history = self.get_private_history(customer_id, limit=5)
        return {
            "customer_id": customer_id,
            "account_id": account_id,
            "shared_account_memory": shared,
            "private_customer_memory": private,
            "private_history_count": len(history),
            "recent_private_history": [
                {"date": h["session_date"], "intent": h["intent"], "summary": h["summary"]}
                for h in history
            ],
        }

    # ------------------------------------------------------------------
    # Short-Term Memory Strategies (Task 4b)
    # ------------------------------------------------------------------
    @staticmethod
    def apply_sliding_window(messages: list[dict[str, str]], window_size: int = 4) -> list[dict[str, str]]:
        """Keep only the most recent `window_size` messages."""
        if window_size <= 0:
            return []
        return messages[-window_size:]

    @staticmethod
    def apply_summarized_history(
        messages: list[dict[str, str]], max_recent: int = 2
    ) -> list[dict[str, str]]:
        """Compress older turns into one summary message and keep `max_recent` verbatim."""
        if len(messages) <= max_recent:
            return list(messages)
        older = messages[:-max_recent] if max_recent > 0 else messages
        recent = messages[-max_recent:] if max_recent > 0 else []
        summary_parts = [f"{m['role']}: {m['content'][:60]}" for m in older]
        summary_msg = {
            "role": "system",
            "content": "Earlier conversation summary: " + " | ".join(summary_parts),
        }
        return [summary_msg] + recent

    # ------------------------------------------------------------------
    # Token Budget Management (Task 4e)
    # ------------------------------------------------------------------
    @staticmethod
    def fit_to_token_budget(
        system_prompt: str,
        memory_text: str,
        history_messages: list[dict[str, str]],
        user_message: str,
        total_budget: int = 3000,
        reply_reserve: int = 400,
    ) -> dict[str, Any]:
        """Fit prompt components within (total_budget - reply_reserve) by trimming history then memory."""
        available = total_budget - reply_reserve
        sys_tokens = estimate_tokens(system_prompt)
        user_tokens = estimate_tokens(user_message)
        mem_tokens = estimate_tokens(memory_text)

        trimmed_history = list(history_messages)
        cut_items: list[str] = []

        def current_total() -> int:
            hist_tokens = sum(estimate_tokens(m["content"]) for m in trimmed_history)
            return sys_tokens + user_tokens + mem_tokens + hist_tokens

        # Priority 1: drop oldest short-term history turns
        while current_total() > available and trimmed_history:
            removed = trimmed_history.pop(0)
            cut_items.append(f"history_turn({removed['role']})")

        # Priority 2: truncate memory block if still over budget
        trimmed_memory = memory_text
        if current_total() > available and trimmed_memory:
            max_mem_chars = max(0, (available - sys_tokens - user_tokens) * 4)
            trimmed_memory = trimmed_memory[:max_mem_chars]
            mem_tokens = estimate_tokens(trimmed_memory)
            cut_items.append("memory_truncated")

        return {
            "system_prompt": system_prompt,
            "memory_text": trimmed_memory,
            "history_messages": trimmed_history,
            "user_message": user_message,
            "used_tokens": current_total(),
            "available_tokens": available,
            "cut_items": cut_items,
        }
