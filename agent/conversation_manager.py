"""External conversation state and end-to-end turn orchestration for ServiceMate."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from pydantic import BaseModel, Field

from agent.intent_extractor import ExtractedIntent, IntentExtractor
from agent.llm_client import BaseLLMClient
from agent.output_validator import OutputValidator
from agent.react_loop import ReActAgent, ReActResult
from database.database import DatabaseManager
from memory.memory_manager import MemoryManager, estimate_tokens
from memory.privacy import AuthorizationManager
from tools.base import ToolResult
from tools.meter_tools import submit_meter_reading


class ConversationState(BaseModel):
    """Conversation state stored outside the LLM and persisted in SQLite for restart recovery."""

    session_id: str
    customer_id: str
    account_id: str
    session_date: str = "2026-12-09"
    current_intent: str | None = None
    extracted_params: dict[str, Any] = Field(default_factory=dict)
    pending_confirmation: dict[str, Any] | None = None
    pending_memory_consent: dict[str, str] | None = None
    tool_observations: list[dict[str, Any]] = Field(default_factory=list)
    task_status: str = "IDLE"
    error_count: int = 0
    short_term_history: list[dict[str, str]] = Field(default_factory=list)


class ConversationManager:
    """Coordinates state, memory, intent extraction, validation, ReAct loop, and persistence."""

    def __init__(
        self,
        db: DatabaseManager,
        llm_client: BaseLLMClient,
        system_prompt: str,
        prompt_mode: str = "few_shot",
        short_term_strategy: str = "sliding_window",
        window_size: int = 4,
        token_budget: int = 3000,
        enable_cache: bool = True,
    ):
        self.db = db
        self.auth = AuthorizationManager(db)
        self.memory = MemoryManager(db, self.auth)
        self.llm_client = llm_client
        self.system_prompt = system_prompt
        self.extractor = IntentExtractor(llm_client, system_prompt, prompt_mode=prompt_mode)
        self.validator = OutputValidator()
        self.react = ReActAgent(db, self.auth)
        self.short_term_strategy = short_term_strategy
        self.window_size = window_size
        self.token_budget = token_budget
        self.enable_cache = enable_cache
        self._read_cache: dict[str, ToolResult] = {}

    def load_or_create_state(
        self, session_id: str, customer_id: str, account_id: str, session_date: str = "2026-12-09"
    ) -> ConversationState:
        """Load persisted conversation state from SQLite (survives program restart) or create new."""
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT state_json FROM conversation_states WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        if row is not None:
            return ConversationState.model_validate_json(row["state_json"])
        state = ConversationState(
            session_id=session_id,
            customer_id=customer_id,
            account_id=account_id,
            session_date=session_date,
        )
        self.save_state(state)
        return state

    def save_state(self, state: ConversationState) -> None:
        """Persist conversation state to SQLite."""
        now = datetime.now(timezone.utc).isoformat()
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO conversation_states (session_id, customer_id, account_id, state_json, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    customer_id = excluded.customer_id,
                    account_id = excluded.account_id,
                    state_json = excluded.state_json,
                    updated_at = excluded.updated_at
                """,
                (state.session_id, state.customer_id, state.account_id, state.model_dump_json(), now),
            )

    def handle_turn(
        self,
        session_id: str,
        customer_id: str,
        account_id: str,
        user_message: str,
        session_date: str = "2026-12-09",
        simulate_backend_failure: bool = False,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        """Process one user turn end-to-end and return response + telemetry."""
        state = self.load_or_create_state(session_id, customer_id, account_id, session_date)
        state.short_term_history.append({"role": "user", "content": user_message})

        # Short-term memory strategy + token budget enforcement
        if self.short_term_strategy == "summarized":
            recent_hist = self.memory.apply_summarized_history(
                state.short_term_history[:-1], max_recent=2
            )
        else:
            recent_hist = self.memory.apply_sliding_window(
                state.short_term_history[:-1], window_size=self.window_size
            )

        # Build safe memory context (only authorized shared + own private)
        try:
            shared_mem = self.memory.get_shared_memory(customer_id, account_id)
        except PermissionError:
            shared_mem = {}
        private_mem = self.memory.get_private_memory(customer_id)
        memory_text = json.dumps({"shared": shared_mem, "private": private_mem})

        budget_info = self.memory.fit_to_token_budget(
            system_prompt=self.system_prompt,
            memory_text=memory_text,
            history_messages=recent_hist,
            user_message=user_message,
            total_budget=self.token_budget,
        )

        # 1. Structured intent extraction
        llm_resp = self.extractor.extract_raw(
            customer_message=user_message,
            context_summary=f"account={account_id}; pending_conf={bool(state.pending_confirmation)}",
            temperature=temperature,
        )
        val_res = self.validator.validate_and_recover(llm_resp.text, default_account_id=account_id)
        intent_obj = val_res.intent_obj
        assert intent_obj is not None

        state.current_intent = intent_obj.intent
        state.extracted_params = intent_obj.model_dump(exclude_none=True)

        cache = self._read_cache if self.enable_cache else None
        react_result: ReActResult | None = None
        reply = ""

        # 2. Handle pending memory consent first if user confirms/cancels
        if state.pending_memory_consent and intent_obj.intent in {"confirm_action", "cancel_action"}:
            if intent_obj.intent == "confirm_action":
                k = state.pending_memory_consent["key"]
                v = state.pending_memory_consent["value"]
                self.memory.set_private_memory(customer_id, k, v, consent_given=True)
                reply = f"Got it — I have saved your personal preference ({k}: {v})."
                state.task_status = "COMPLETED"
            else:
                reply = "Okay, I did not save that personal preference."
                state.task_status = "CANCELLED"
            state.pending_memory_consent = None

        # 3. Handle pending meter-reading confirmation
        elif state.pending_confirmation and intent_obj.intent in {"confirm_action", "cancel_action"}:
            pending = state.pending_confirmation
            if intent_obj.intent == "confirm_action":
                res = submit_meter_reading(
                    db=self.db,
                    auth=self.auth,
                    customer_id=customer_id,
                    account_id=pending["account_id"],
                    reading=pending["reading"],
                    confirmation_id=pending["confirmation_id"],
                    confirmed=True,
                )
                state.tool_observations.append(res.model_dump())
                if res.success:
                    status_tag = "already recorded" if res.idempotent_replay else "recorded"
                    reply = (
                        f"Confirmed! Meter reading of {res.data['reading_kwh']:.1f} kWh for "
                        f"{res.data['account_id']} has been {status_tag} "
                        f"(Confirmation ID: {res.data['confirmation_id']})."
                    )
                    state.task_status = "COMPLETED"
                    self.memory.add_private_history(
                        customer_id,
                        account_id,
                        session_id,
                        session_date,
                        "submit_meter_reading",
                        f"Submitted meter reading {res.data['reading_kwh']} kWh on {account_id}.",
                    )
                else:
                    reply = f"Submission failed ({res.error_code}): {res.error_message}"
                    state.task_status = "FAILED"
                    state.error_count += 1
            else:
                reply = "Meter reading submission cancelled. No changes were made."
                state.task_status = "CANCELLED"
            state.pending_confirmation = None

        # 4. Handle missing required fields -> ask clarifying question
        elif intent_obj.required_fields_missing:
            missing_str = ", ".join(intent_obj.required_fields_missing)
            reply = f"Could you please provide the missing detail(s): {missing_str}?"
            state.task_status = "AWAITING_CLARIFICATION"

        # 5. Privacy & memory intents
        elif intent_obj.intent == "save_preference":
            key = intent_obj.memory_key or "customer_preference"
            val = intent_obj.memory_value or user_message
            state.pending_memory_consent = {"key": key, "value": val}
            state.task_status = "AWAITING_CONSENT"
            reply = (
                f"Would you like me to save this personal preference to your private memory: "
                f"'{val}'? Please reply 'confirm' or 'cancel'."
            )

        elif intent_obj.intent == "inspect_memory":
            try:
                info = self.memory.describe_remembered_facts(customer_id, account_id)
                reply = (
                    f"Here is what I remember for you ({customer_id}): "
                    f"Shared account ({account_id}) facts: {info['shared_account_memory']}; "
                    f"Your private preferences: {info['private_customer_memory']}; "
                    f"Your private history entries: {info['private_history_count']}."
                )
                state.task_status = "COMPLETED"
            except PermissionError as exc:
                reply = f"Access denied: {exc}"
                state.task_status = "FAILED"

        elif intent_obj.intent == "forget_memory":
            target = intent_obj.memory_key or ""
            removed = self.memory.forget_private_fact(customer_id, target)
            if removed > 0:
                reply = f"Done. I have forgotten '{target}' and removed {removed} matching record(s) from your memory."
            else:
                reply = f"I checked your private memory and found no stored records matching '{target}'."
            state.task_status = "COMPLETED"

        elif intent_obj.intent == "out_of_scope":
            reply = (
                "I'm ServiceMate, an electricity customer service assistant. I can help with "
                "electricity bills, area outages, meter readings, and your account preferences, "
                "but I cannot help with requests outside electricity customer service."
            )
            state.task_status = "REFUSED_OUT_OF_SCOPE"

        # 6. Execute ReAct loop for tool-using intents
        else:
            react_result = self.react.run(
                intent_obj=intent_obj,
                customer_id=customer_id,
                account_id=account_id,
                simulate_backend_failure=simulate_backend_failure,
                cache=cache,
            )
            reply = react_result.final_response
            state.task_status = react_result.status
            if react_result.pending_confirmation:
                state.pending_confirmation = react_result.pending_confirmation
            if react_result.status == "FAILED":
                state.error_count += 1
            for s in react_result.steps:
                if s.observation:
                    state.tool_observations.append(s.observation)
            if react_result.status == "COMPLETED":
                self.memory.add_private_history(
                    customer_id,
                    account_id,
                    session_id,
                    session_date,
                    intent_obj.intent,
                    reply[:160],
                )

        state.short_term_history.append({"role": "assistant", "content": reply})
        self.save_state(state)

        total_in = llm_resp.input_tokens + budget_info["used_tokens"]
        total_out = llm_resp.output_tokens + estimate_tokens(reply)
        return {
            "reply": reply,
            "intent": intent_obj.model_dump(),
            "schema_valid": val_res.valid,
            "schema_recovered": val_res.recovered,
            "task_status": state.task_status,
            "pending_confirmation": state.pending_confirmation,
            "pending_memory_consent": state.pending_memory_consent,
            "react_steps": [s.__dict__ for s in react_result.steps] if react_result else [],
            "tool_calls": react_result.tool_calls if react_result else [],
            "tokens": {"input": total_in, "output": total_out},
            "latency_ms": llm_resp.latency_ms,
            "budget_cut_items": budget_info["cut_items"],
        }
