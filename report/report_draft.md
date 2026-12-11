# ServiceMate: A Tool-Using Conversational Agent with Memory
**BITS Pilani WILP • AIMLCZG521 — Conversational AI • Group Assignment 1**

---

## Page 1: Team Details, Links & Variant Calculation

* **Group Number:** `141`
* **Assigned Variant:** `V33` (Section 5.3 Variant Table: Group `141` → **Domain:** Electricity Customer Service | **Special Challenge:** 3. Shared Family Account)
* **GitHub Repository:** https://github.com/UjjwalMittal-wilp/servicemate *(Tag: `assignment-1`)*
* **Demo Video (Microsoft Stream):** `[INSERT MICROSOFT STREAM VIDEO LINK]`

| Student Name | BITS ID |
|---|---|
| Ujjwal Mittal | `2025aa05626` |
| Saurabh Sudhir Bade | `2025aa05203` |
| Rohit Kumar | `2025aa05867` |
| Srilatha G | `2025aa05899` |

---

## Task 1 — Design

### 1(a) Service Description
ServiceMate is a conversational customer service desk assistant for residential **electricity utility** customers, supporting **shared family accounts** (Variant V33).
* **Users:** Multiple authorized members of a household sharing an electricity account (e.g., `Rahul` as owner, `Priya` as family member, and `Vikram` as read-only member on `AC101`), as well as independent account holders (`Ananya` on `AC202`).
* **3 Core Capabilities:**
  1. **Account & Outage Queries:** Retrieve monthly electricity bills (`check_bill`) and area power outage status (`check_outage`).
  2. **Validated Meter Reading Submission:** Check previous meter readings (`get_meter_reading`), validate business rules, gate changes behind explicit confirmation, and persist readings idempotently (`submit_meter_reading`).
  3. **Cross-Session Shared & Private Memory:** Maintain shared account facts (`service_address`, `plan_name`) separately from each customer's private preferences and interaction history across restarts.
* **Strict Boundaries (What ServiceMate Must Never Do):** Never execute raw SQL from an LLM, never modify database state without explicit confirmation, never fabricate tool outputs on backend failure, and never leak one family member's private preferences or history to another member.

### 1(b) System Architecture
*(Include the Mermaid diagram from `servicemate/docs/architecture.md`)*
* **Key Design Choices & Rejected Alternatives:**
  * **External SQLite State (`conversation_states`)** vs. in-memory Python dictionaries: chosen so interrupted tasks (e.g., pending meter-reading confirmation) survive program restarts.
  * **Code-Level Authorization (`AuthorizationManager`)** vs. prompt-only privacy rules: chosen because system prompts alone cannot guarantee isolation; all DB queries enforce `customer_id` and `account_id` membership.
  * **Typed Pydantic Tools** vs. LLM-generated SQL: prevents SQL injection and enforces idempotency (`confirmation_id`) and domain rules in Python.

### 1(c) Pattern Selection
* **Deterministic Single-Tool Route:** Simple single-turn queries like *"Is there a power outage in Sector 14?"* require only `check_outage(area_code)` with no multi-step planning.
* **Controlled ReAct Loop:** Multi-step requests like *"Check my previous meter reading and submit 4950 kWh"* require sequential observation (`get_meter_reading` → validate against `4862.0 kWh` → request confirmation → `submit_meter_reading`) and error adaptation.
* **Non-Agentic Clarification / Refusal:** Missing-parameter turns (`"Check my bill"`) and out-of-scope turns (`"Book me a flight"`) are handled immediately without invoking tools.

### 1(d) Agent Lifecycle (Real System Output)
Prompt: `"Check my previous meter reading and submit 4950 kWh"` (Customer: `CUST_RAHUL`, Account: `AC101`)
1. **Understand:** `IntentExtractor` + `OutputValidator` produced `{"intent": "multi_step_meter_submit", "account_id": "AC101", "meter_reading": 4950.0, "requires_confirmation": true, "tool_name": "get_meter_reading", "confidence": 0.94}`.
2. **Plan & Act (Step 1):** Thought: *"First check previous meter reading for AC101 to validate new reading."* → Tool: `get_meter_reading(account_id="AC101")` (`122` step tokens).
3. **Observe:** `{"success": true, "previous_reading_kwh": 4862.0, "reading_date": "2026-11-30"}`.
4. **Respond (Turn 1):** *"Your previous meter reading for AC101 is 4862.0 kWh (on 2026-11-30). Please confirm if you want me to submit the new reading of 4950.0 kWh (Confirmation ID: CONF-F7C8904E)."* (`1116` input tokens, `93` output tokens).
5. **Confirm (Turn 2 — `"confirm"`):** Executes `submit_meter_reading(..., confirmed=True)` → *"Confirmed! Meter reading of 4950.0 kWh for AC101 has been recorded."* (`1149` input tokens, `63` output tokens).

---

## Task 2 — Prompting and Structured Output

### 2(a) System Prompt Evolution
* **v1 (`prompts/system_prompt_v1.txt`):** Minimal 4-line instruction.
* **v2 (`prompts/system_prompt.txt`):** Added explicit `ExtractedIntent` field definitions, V33 shared/private privacy rules, confirmation rules, and out-of-scope refusal guidelines.
* **Measured Comparison (34 fixed test cases, `deterministic-v1`):**
  * `v1_zero_shot`: `9,346` input tokens (`378.41` avg tokens/case), `100%` completion.
  * `v2_few_shot`: `49,210` input tokens (`1,550.88` avg tokens/case), `100%` completion.

### 2(b) Structured Output & Prompting Approaches
* Schema: `ExtractedIntent` Pydantic model (`intent`, `secondary_intent`, `account_id`, `billing_month`, `area_code`, `meter_reading`, `memory_key`, `memory_value`, `required_fields_missing`, `requires_confirmation`, `tool_name`, `confidence`).
* Compared `zero_shot` vs `few_shot` across all 34 cases (`TC01–TC34`), including harder cases (`TC07–TC10` missing details and `TC11–TC13` multi-request queries).

### 2(c) Checking and Recovery
`OutputValidator.validate_and_recover()` (`agent/output_validator.py`) strips markdown fences (` ```json ... ``` `), aligns mismatched `tool_name` to `INTENT_TO_TOOL`, enforces `requires_confirmation=True` on data-changing intents, validates `YYYY-MM` month format, and falls back safely to `out_of_scope` with `clarification` on unparseable JSON—verified in `test_agent.py`.

### 2(d) Generation Settings
* **Intent Extraction:** `temperature=0.0`, `max_tokens=300` for deterministic JSON schema adherence.
* **Response Synthesis:** `temperature=0.1`, `max_tokens=400` (within the `reply_reserve_tokens=400` budget).

---

## Task 3 — Tools and ReAct

### 3(a) Tools & Safety Checks
* `check_bill(account_id, billing_month)` — validates `YYYY-MM`, checks `view_bill` authorization.
* `check_outage(area_code)` — queries `outages` by `area_code` or `area_name`.
* `get_meter_reading(account_id)` — returns latest reading and history.
* `submit_meter_reading(account_id, reading, confirmation_id, confirmed)` — enforces `confirmed=True`, positive reading (`> 0`), `>= previous_reading` (`4862.0 kWh`), single-cycle jump `<= 5000.0 kWh`, `can_submit_reading` permission, and `confirmation_id` `UNIQUE` constraint for idempotency.

### 3(b) ReAct Loop
`ReActAgent` (`agent/react_loop.py`) executes `Understand → Plan → Act → Observe → Repeat → Respond` with `max_steps=6`, `seen_failed` deduplication (never repeats identical failed calls), and `execute_with_retry` (`max_retries=2`) for transient `BACKEND_ERROR`s.

### 3(c) Comparison with Baseline
Compared `ReActAgent` vs `BaselineSingleShotAgent` on `multi_query` (`check_bill` + `check_outage` on `AC101`):
* **`ReActAgent`:** `status = COMPLETED`, `2` tool calls executed (`check_bill`, `check_outage`).
* **`BaselineSingleShotAgent`:** `status = FAILED`, `0` tool calls executed (cannot orchestrate multi-tool or multi-step observation flows).

### 3(d) Failures and Restart Recovery
* Simulated `BACKEND_ERROR` (`TC31`) retries up to `max_retries=2` and returns an honest failure without fabricating results.
* `test_interrupted_confirmation_survives_program_restart` (`tests/test_memory.py`) proves a pending meter submission paused in Process 1 resumes and completes in Process 2 from SQLite `conversation_states`.

---

## Task 4 — Conversation State and Memory

### 4(a) Conversation State
`ConversationState` (`agent/conversation_manager.py`) stores `session_id`, `customer_id`, `account_id`, `session_date`, `current_intent`, `extracted_params`, `pending_confirmation`, `pending_memory_consent`, `tool_observations`, `task_status`, `error_count`, and `short_term_history` in SQLite.

### 4(b) Short-Term Memory Comparison (10-turn conversation)
* **Sliding Window (`window_size=4`):** `72` tokens (`4` messages retained verbatim; drops turns `0–5`).
* **Summarized History (`max_recent=2`):** `186` tokens (`3` messages: `1` summary of turns `0–7` + `2` verbatim turns; preserves early context at higher token cost).

### 4(c) Long-Term Memory (3 Sessions Across Different Dates)
Verified in `test_three_sessions_different_dates_update_and_forget_across_restart`:
* `2026-12-01` (Session 1): Rahul consents and saves `"I prefer SMS alerts"`.
* `2026-12-05` (Session 2, fresh restart): Rahul updates `preferred_contact` to `"I prefer email alerts now"` (replaces old fact).
* `2026-12-09` (Session 3, fresh restart): `"Forget preferred_contact"` deletes matching rows from `private_memory`, `private_history`, and `conversation_states`.

### 4(d) Privacy Rules
1. Explicit consent required before `set_private_memory`.
2. `"What do you remember about me?"` (`inspect_memory`) reports only authorized shared facts + caller's own private facts/history.
3. Strict `customer_id` isolation in SQLite queries.
4. `redact_personal_data()` (`memory/privacy.py`) strips names/addresses before writing `logs/eval_logs.jsonl`.

### 4(e) Token Budget
`fit_to_token_budget()` enforces `total_budget=3000` with `reply_reserve=400` (`available=2600`), trimming oldest `history_messages` first and truncating `memory_text` second if needed.

---

## Task 5 — Model, Cost and Reliability

### 5(a) Model Comparison (34 Fixed Test Cases)
| Model | Task Completion | Avg Latency (ms) | Total Tokens (In / Out) | Avg Tokens / Case | Est. Cost (34 cases @ \$0.0005/1K) |
|---|---|---|---|---|---|
| `deterministic-v1` | **100.0%** (`34/34`) | `6.873` | `49,210` / `3,520` | `1,550.88` | `\$0.026365` |
| `deterministic-fast` | **100.0%** (`34/34`) | `2.934` | `49,210` / `3,520` | `1,550.88` | `\$0.026365` |
| `google/gemma-4-e4b` | **64.71%** (`22/34`) | `172,012.338` (`172.01 s`) | `51,239` / `24,727` | `2,234.29` | `\$0.037983` |

* **Key Observation:** `google/gemma-4-e4b` generated **7.02× more output tokens** (`24,727` vs `3,520`) due to verbose reasoning/JSON formatting, and achieved `64.71%` (`22/34`) pass rate with local inference latency averaging `172.01 s` per case. `deterministic-v1` is recommended for deterministic CI/business-rule enforcement, while `google/gemma-4-e4b` demonstrates real open-weight LLM behavior and highlights where prompt/schema recovery is essential.

### 5(b) Optimisation & 5(c) Monthly Cost Estimate
* **Optimisation:** Prompt compression (`v2_few_shot` → `v1_zero_shot`) + read-only tool caching (`_read_cache`).
* **Measured Effect:** Average tokens per case dropped from **1,550.88** to **378.41** (`-75.6%`) with `100%` task completion retained.
* **Monthly Cost (15,000 sessions/month = 500/day × 30 days, at \$0.0005 / 1K tokens):** **\$11.63/month** (before) → **\$2.84/month** (after).

---

## Task 6 — Special Challenge (V33) & Own Improvement
* **Special Challenge (Shared Family Account):** `account_members` table grants `Rahul` (`owner`) and `Priya` (`family_member`) shared access to `AC101`, while `private_memory` and `private_history` are strictly keyed by `customer_id`. Edge cases tested: `Rahul` denied on `Ananya`'s `AC202`; read-only member `Vikram` allowed to view bills on `AC101` but denied `submit_meter_reading`.
* **Own Improvement:** **Privacy-Aware Account Authorization with Audit Events** (`audit_events` SQLite table recording `ALLOW`/`DENY`, `customer_id`, `account_id`, `action`, `resource`, `reason` for every access check).

---

## Task 7 — Evaluation, Failure Analysis & Evidence

### 7(a) Response Quality Evaluation
`[INSERT SAMPLE SIZE, CRITERIA (e.g. Accuracy, Clarity, Safety on 1–5 scale), AND SCORES]`

### 7(b) Failure Analysis & Lessons Learned
1. **Multi-Step & Tool Routing Drift in `google/gemma-4-e4b` (`TC14`, `TC16`, `TC24`):**
   * *What went wrong:* On `TC14` (`"Check my previous meter reading and submit 4950 kWh"`), `google/gemma-4-e4b` emitted `check_outage` and `AWAITING_CLARIFICATION` (`error_info: "Expected COMPLETED, got AWAITING_CLARIFICATION"`) instead of `get_meter_reading` → confirmation. On `TC24`, it classified Vikram's unauthorized meter submission as `REFUSED_OUT_OF_SCOPE` instead of letting `AuthorizationManager` deny it.
   * *Lesson:* Small open-weight models (`4B`) struggle with multi-intent JSON fields under strict `max_tokens=300` and benefit from few-shot examples + code-level `OutputValidator` normalization.
2. **Clarification & Substring Mismatches in `google/gemma-4-e4b` (`TC07`, `TC11`, `TC12`, `TC29`, `TC30`):**
   * *What went wrong:* On `TC07` (`Expected AWAITING_CLARIFICATION, got AWAITING_CLARIFICATION`), `TC11`/`TC12`, and `TC29`/`TC30`, the model reached the right `tool_result_status` but omitted an expected keyword/field from the structured output or reply.
   * *Lesson:* Decouple semantic evaluation from rigid substring checks when evaluating generative LLMs.
3. **Engineering Fixes Applied During Development:**
   * Adjusted `test_short_term_memory_strategies_and_token_budget` budget to `250` (`reserve=50`) so `fit_to_token_budget` trimming was genuinely exercised.
   * Refactored `test_fastapi_endpoints_smoke` to invoke FastAPI route handlers directly (`56/56` tests passing in `2.82s`) after `TestClient(app)` blocked on `anyio` in the Windows sandbox.

### 7(c) Evidence Appendix
1. **BITS Prayogshala Verification:** `[INSERT SCREENSHOT]`
2. **Confirmation Before a Change:** `[INSERT SCREENSHOTS: AWAITING_CONFIRMATION -> COMPLETED]`
3. **Recovery from a Failure:** `[INSERT SCREENSHOT: Simulated BACKEND_ERROR / Business Rule Violation]`
4. **Memory After a Restart:** `[INSERT SCREENSHOT: Saved -> Restarted -> "What do you remember about me?" -> "Forget ..."]`
5. **Shared Family Account Isolation (V33) & Audit Events:** `[INSERT SCREENSHOTS: Rahul vs Priya + DENY Audit Event]`

---

## Contribution Matrix

| Student Name | BITS ID | Owned Component | Files / Functions | Commit / PR Links | Video Timestamps |
|---|---|---|---|---|---|
| Ujjwal Mittal | `2025aa05626` | `[INSERT]` | `[INSERT]` | `[INSERT]` | `01:30–05:00` |
| Saurabh Sudhir Bade | `2025aa05203` | `[INSERT]` | `[INSERT]` | `[INSERT]` | `05:00–08:30` |
| Rohit Kumar | `2025aa05867` | `[INSERT]` | `[INSERT]` | `[INSERT]` | `08:30–12:00` |
| Srilatha G | `2025aa05899` | `[INSERT]` | `[INSERT]` | `[INSERT]` | `12:00–15:30` |

## AI Assistance Disclosure
AI coding assistance was used during development to scaffold boilerplate modules, generate synthetic test cases, and structure documentation; all code, tests (`56 passed`), and evaluation metrics (`eval_logs.jsonl`) were executed and verified locally by the team.
