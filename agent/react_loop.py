"""ReAct-style agent loop (Understand -> Plan -> Act -> Observe -> Repeat -> Respond) and baseline."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from agent.intent_extractor import ExtractedIntent
from database.database import DatabaseManager
from memory.memory_manager import estimate_tokens
from memory.privacy import AuthorizationManager
from tools.base import ToolResult, execute_with_retry
from tools.bill_tools import check_bill
from tools.meter_tools import MAX_SINGLE_CYCLE_JUMP_KWH, get_meter_reading, submit_meter_reading
from tools.outage_tools import check_outage


@dataclass
class ReActStep:
    """One iteration of the ReAct loop."""

    step_number: int
    thought: str
    action: str | None
    action_input: dict[str, Any]
    observation: dict[str, Any] | None
    tokens_used: int = 0


@dataclass
class ReActResult:
    """Full trace and outcome of a ReAct loop execution."""

    final_response: str
    steps: list[ReActStep] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    pending_confirmation: dict[str, Any] | None = None
    status: str = "COMPLETED"
    total_tokens: int = 0


class ReActAgent:
    """Controlled ReAct loop with bounded steps, error adaptation, and confirmation gating."""

    def __init__(
        self,
        db: DatabaseManager,
        auth: AuthorizationManager,
        max_steps: int = 6,
        max_retries: int = 2,
    ):
        self.db = db
        self.auth = auth
        self.max_steps = max_steps
        self.max_retries = max_retries

    def _call_tool(
        self,
        tool_name: str,
        args: dict[str, Any],
        customer_id: str,
        simulate_backend_failure: bool = False,
        cache: dict[str, ToolResult] | None = None,
    ) -> ToolResult:
        """Dispatch a validated tool call with optional read-only caching and retry."""
        cache_key = f"{tool_name}:{customer_id}:{sorted(args.items())}"
        if cache is not None and tool_name in {"check_bill", "check_outage", "get_meter_reading"}:
            if cache_key in cache:
                return cache[cache_key]

        def _invoke() -> ToolResult:
            if simulate_backend_failure:
                return ToolResult(
                    success=False,
                    tool_name=tool_name,
                    error_code="BACKEND_ERROR",
                    error_message="Electricity backend service temporarily unavailable (simulated).",
                )
            if tool_name == "check_bill":
                return check_bill(
                    self.db, self.auth, customer_id, args["account_id"], args["billing_month"]
                )
            if tool_name == "check_outage":
                return check_outage(self.db, args["area_code"])
            if tool_name == "get_meter_reading":
                return get_meter_reading(self.db, self.auth, customer_id, args["account_id"])
            if tool_name == "submit_meter_reading":
                return submit_meter_reading(
                    self.db,
                    self.auth,
                    customer_id,
                    args["account_id"],
                    args["reading"],
                    args["confirmation_id"],
                    confirmed=bool(args.get("confirmed", False)),
                )
            return ToolResult(
                success=False,
                tool_name=tool_name,
                error_code="UNKNOWN_TOOL",
                error_message=f"Unknown tool: {tool_name}",
            )

        res = execute_with_retry(_invoke, max_retries=self.max_retries)
        if cache is not None and res.success and tool_name in {"check_bill", "check_outage", "get_meter_reading"}:
            cache[cache_key] = res
        return res

    def run(
        self,
        intent_obj: ExtractedIntent,
        customer_id: str,
        account_id: str,
        simulate_backend_failure: bool = False,
        cache: dict[str, ToolResult] | None = None,
    ) -> ReActResult:
        """Execute the ReAct loop for the extracted intent."""
        target_account = (intent_obj.account_id or account_id).upper()
        steps: list[ReActStep] = []
        tool_calls: list[dict[str, Any]] = []
        seen_failed: set[str] = set()
        total_tokens = 0

        # Build initial plan queue of (thought, tool_name, args)
        plan: list[tuple[str, str, dict[str, Any]]] = []
        if intent_obj.intent == "check_bill":
            plan.append((
                f"Need to retrieve bill for {target_account} ({intent_obj.billing_month}).",
                "check_bill",
                {"account_id": target_account, "billing_month": intent_obj.billing_month},
            ))
        elif intent_obj.intent == "check_outage":
            plan.append((
                f"Need to check outage status for area {intent_obj.area_code}.",
                "check_outage",
                {"area_code": intent_obj.area_code},
            ))
        elif intent_obj.intent == "get_meter_reading":
            plan.append((
                f"Need to retrieve previous meter reading for {target_account}.",
                "get_meter_reading",
                {"account_id": target_account},
            ))
        elif intent_obj.intent == "multi_query":
            plan.append((
                f"Multi-query step 1: check bill for {target_account} ({intent_obj.billing_month}).",
                "check_bill",
                {"account_id": target_account, "billing_month": intent_obj.billing_month},
            ))
            plan.append((
                f"Multi-query step 2: check outage for {intent_obj.area_code}.",
                "check_outage",
                {"area_code": intent_obj.area_code},
            ))
        elif intent_obj.intent in {"submit_meter_reading", "multi_step_meter_submit"}:
            # Always observe previous meter reading first before requesting confirmation!
            plan.append((
                f"First check previous meter reading for {target_account} to validate new reading.",
                "get_meter_reading",
                {"account_id": target_account},
            ))

        observations: list[ToolResult] = []
        step_num = 0

        while plan and step_num < self.max_steps:
            step_num += 1
            thought, tool_name, args = plan.pop(0)
            call_sig = f"{tool_name}:{sorted(args.items())}"
            if call_sig in seen_failed:
                steps.append(
                    ReActStep(
                        step_number=step_num,
                        thought="Skipping repeated identical failed tool call.",
                        action=None,
                        action_input={},
                        observation={"skipped": call_sig},
                        tokens_used=12,
                    )
                )
                break

            res = self._call_tool(
                tool_name,
                args,
                customer_id=customer_id,
                simulate_backend_failure=simulate_backend_failure,
                cache=cache,
            )
            obs_dict = res.model_dump()
            step_tok = estimate_tokens(thought) + estimate_tokens(str(args)) + estimate_tokens(str(obs_dict))
            total_tokens += step_tok

            steps.append(
                ReActStep(
                    step_number=step_num,
                    thought=thought,
                    action=tool_name,
                    action_input=args,
                    observation=obs_dict,
                    tokens_used=step_tok,
                )
            )
            tool_calls.append({"tool_name": tool_name, "args": args, "success": res.success, "error_code": res.error_code})
            observations.append(res)

            if not res.success:
                seen_failed.add(call_sig)
                # Adapt plan on failure: do not proceed to dependent submission if check failed
                if res.error_code in {"UNAUTHORIZED", "BACKEND_ERROR"}:
                    return ReActResult(
                        final_response=f"I could not complete your request: {res.error_message}",
                        steps=steps,
                        tool_calls=tool_calls,
                        status="FAILED",
                        total_tokens=total_tokens,
                    )
                continue

            # Dependent step: after getting previous meter reading for a submission request
            if (
                intent_obj.intent in {"submit_meter_reading", "multi_step_meter_submit"}
                and tool_name == "get_meter_reading"
            ):
                proposed = intent_obj.meter_reading
                prev_val = float(res.data["previous_reading_kwh"])
                if proposed is None or proposed <= 0:
                    return ReActResult(
                        final_response="Meter reading must be a positive number greater than zero.",
                        steps=steps,
                        tool_calls=tool_calls,
                        status="VALIDATION_ERROR",
                        total_tokens=total_tokens,
                    )
                if proposed < prev_val:
                    return ReActResult(
                        final_response=(
                            f"Cannot submit {proposed:.1f} kWh because it is lower than your "
                            f"previous reading of {prev_val:.1f} kWh (recorded on {res.data['reading_date']})."
                        ),
                        steps=steps,
                        tool_calls=tool_calls,
                        status="BUSINESS_RULE_VIOLATION",
                        total_tokens=total_tokens,
                    )
                if (proposed - prev_val) > MAX_SINGLE_CYCLE_JUMP_KWH:
                    return ReActResult(
                        final_response=(
                            f"Cannot submit {proposed:.1f} kWh automatically: the jump of "
                            f"{proposed - prev_val:.1f} kWh above the previous reading ({prev_val:.1f} kWh) "
                            f"exceeds the {MAX_SINGLE_CYCLE_JUMP_KWH:.0f} kWh single-cycle limit."
                        ),
                        steps=steps,
                        tool_calls=tool_calls,
                        status="BUSINESS_RULE_VIOLATION",
                        total_tokens=total_tokens,
                    )

                # Validated! Gate behind explicit confirmation
                conf_id = f"CONF-{uuid.uuid4().hex[:8].upper()}"
                pending = {
                    "tool_name": "submit_meter_reading",
                    "account_id": target_account,
                    "reading": proposed,
                    "previous_reading": prev_val,
                    "confirmation_id": conf_id,
                }
                return ReActResult(
                    final_response=(
                        f"Your previous meter reading for {target_account} is {prev_val:.1f} kWh "
                        f"(on {res.data['reading_date']}). Please confirm if you want me to submit "
                        f"the new reading of {proposed:.1f} kWh (Confirmation ID: {conf_id})."
                    ),
                    steps=steps,
                    tool_calls=tool_calls,
                    pending_confirmation=pending,
                    status="AWAITING_CONFIRMATION",
                    total_tokens=total_tokens,
                )

        # Synthesize final response strictly from observed tool results
        reply_parts: list[str] = []
        for obs in observations:
            if not obs.success:
                reply_parts.append(f"{obs.tool_name} failed ({obs.error_code}): {obs.error_message}")
            elif obs.tool_name == "check_bill":
                d = obs.data
                reply_parts.append(
                    f"Bill for {d['account_id']} ({d['billing_period']}): ₹{d['bill_amount_inr']:.2f} "
                    f"for {d['units_kwh']} kWh, due {d['due_date']}, status: {d['payment_status']}."
                )
            elif obs.tool_name == "check_outage":
                d = obs.data
                if d["outage_status"] == "NO_REPORTED_OUTAGE":
                    reply_parts.append(f"No reported outages in {d['affected_area']}.")
                else:
                    reply_parts.append(
                        f"Outage in {d['affected_area']} ({d['area_code']}): {d['outage_status']} — "
                        f"{d['reason']}. Estimated restoration: {d.get('estimated_restoration') or 'TBD'}."
                    )
            elif obs.tool_name == "get_meter_reading":
                d = obs.data
                reply_parts.append(
                    f"Latest meter reading for {d['account_id']}: {d['previous_reading_kwh']:.1f} kWh "
                    f"(recorded on {d['reading_date']})."
                )

        final_text = " ".join(reply_parts) if reply_parts else "No actions were executed."
        return ReActResult(
            final_response=final_text,
            steps=steps,
            tool_calls=tool_calls,
            status="COMPLETED",
            total_tokens=total_tokens,
        )


class BaselineSingleShotAgent:
    """Simpler baseline (Task 3c): executes only a single direct tool call without multi-step observation."""

    def __init__(self, db: DatabaseManager, auth: AuthorizationManager):
        self.db = db
        self.auth = auth

    def run(self, intent_obj: ExtractedIntent, customer_id: str, account_id: str) -> ReActResult:
        target_account = (intent_obj.account_id or account_id).upper()
        if intent_obj.intent == "check_bill":
            res = check_bill(self.db, self.auth, customer_id, target_account, intent_obj.billing_month or "")
        elif intent_obj.intent == "check_outage":
            res = check_outage(self.db, intent_obj.area_code or "")
        elif intent_obj.intent == "get_meter_reading":
            res = get_meter_reading(self.db, self.auth, customer_id, target_account)
        else:
            # Baseline fails to handle multi_query or multi_step_meter_submit properly
            return ReActResult(
                final_response="Baseline single-shot router cannot orchestrate multi-step or multi-tool requests.",
                steps=[],
                tool_calls=[],
                status="FAILED",
                total_tokens=20,
            )

        return ReActResult(
            final_response=str(res.data) if res.success else str(res.error_message),
            steps=[],
            tool_calls=[{"tool_name": res.tool_name, "success": res.success, "error_code": res.error_code}],
            status="COMPLETED" if res.success else "FAILED",
            total_tokens=40,
        )
