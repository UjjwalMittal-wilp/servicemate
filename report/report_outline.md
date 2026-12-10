# AIMLCZG521 — Group Assignment 1 Report Outline (Group 141, Variant V33)

> **Page Limit:** Max 10 pages excluding appendices. Include GitHub URL, Microsoft Stream video URL, and variant calculation on Page 1.

## Page 1: Title, Links & Variant Calculation
- **Group Number:** 141
- **Variant:** V33 (from Section 5.3 table: Domain = **Electricity Customer Service**, Special Challenge = **3. Shared Family Account**)
- **Team Members (4 BITS IDs):** `[BITS_ID_1]`, `[BITS_ID_2]`, `[BITS_ID_3]`, `[BITS_ID_4]`
- **GitHub Repository:** `<URL>` (Tag: `assignment-1`)
- **Demo Video (Microsoft Stream):** `<URL>`

## Task 1 — Design (1 mark)
- **1(a) Service Description:** Users (shared family account members on residential electricity accounts), 3 core capabilities (bill/outage queries, validated meter reading submission, cross-session shared/private memory), strict boundaries (never fabricate tool outputs, never leak private member history).
- **1(b) Architecture:** Insert Mermaid diagram from `docs/architecture.md` matching actual files (`api.py`, `app.py`, `conversation_manager.py`, `react_loop.py`, `memory_manager.py`, `privacy.py`, `database.py`). Explain rejected alternatives.
- **1(c) Pattern Selection:** Contrast deterministic router (single outage query) vs ReAct loop (multi-step meter reading check + confirm + submit).
- **1(d) Agent Lifecycle:** Real trace + token counts per step (`understand -> plan -> act -> observe -> respond`).

## Task 2 — Prompting & Structured Output (1.5 marks)
- **2(a) System Prompt:** Compare `prompts/system_prompt_v1.txt` vs `prompts/system_prompt.txt` with measured numbers from `model_comparison.py`.
- **2(b) Structured Output & Prompting:** `ExtractedIntent` Pydantic schema; compare `zero_shot` vs `few_shot` on all 34 cases and separately on harder cases (`TC07–TC13`).
- **2(c) Checking & Recovery:** `OutputValidator.validate_and_recover` (markdown fence stripping, tool-name alignment, confirmation enforcement, safe fallback).
- **2(d) Generation Settings:** Justify `temperature=0.0` for deterministic JSON extraction vs `0.1–0.3` for natural responses.

## Task 3 — Tools & ReAct (2 marks)
- **3(a) Tools & Safety:** `check_bill`, `check_outage`, `get_meter_reading`, `submit_meter_reading` (confirmation gating + `confirmation_id` idempotency + business rules).
- **3(b) ReAct Loop:** `ReActAgent` trace on dependent calls & error adaptation (`BUSINESS_RULE_VIOLATION`, `BACKEND_ERROR`).
- **3(c) Baseline Comparison:** `ReActAgent` vs `BaselineSingleShotAgent` on multi-step & multi-query cases.
- **3(d) Failures & Restart:** `test_interrupted_confirmation_survives_program_restart` + simulated `BACKEND_ERROR`.

## Task 4 — Conversation State & Memory (2 marks)
- **4(a) Conversation State:** `ConversationState` stored in SQLite `conversation_states`.
- **4(b) Short-Term Memory:** `apply_sliding_window` vs `apply_summarized_history` (tokens vs retention).
- **4(c) Long-Term Memory:** 3-session test across `2026-12-01`, `2026-12-05`, `2026-12-09` with fresh restarts, update, and `forget_private_fact` removing from `private_memory`, `private_history`, and `conversation_states`.
- **4(d) Privacy:** Consent-first saving, `"What do you remember about me?"`, customer isolation, `redact_personal_data` in `eval_logs.jsonl`.
- **4(e) Token Budget:** `fit_to_token_budget` (3000 total, 400 reply reserve).

## Task 5 — Model, Cost & Reliability (0.75 marks)
- **5(a) Model Comparison:** Measured results from `evaluation/model_comparison.py`.
- **5(b) Optimisation:** Prompt compression + read-only tool caching before/after metrics.
- **5(c) Monthly Cost:** 15,000 sessions/month calculation from measured tokens.

## Task 6 — Special Challenge (V33) & Own Improvement (0.5 marks)
- **Special Challenge (Shared Family Account):** `AC101` (`Rahul`, `Priya`, `Vikram`) vs `AC202` (`Ananya`); edge cases tested in `tests/test_privacy.py`.
- **Own Improvement:** Privacy-aware account authorization with `audit_events` (`ALLOW`/`DENY` trail).

## Task 7 — Report, Quality, Failures & Evidence Appendix (0.75 marks)
- **7(a) Response Quality:** Rubric & sample evaluation.
- **7(b) Failure Analysis & Lessons Learned:** Real bugs encountered and fixed with log proof.
- **7(c) Evidence Appendix:** Screenshots/console output of: (1) confirmation before change, (2) failure recovery, (3) memory after restart.

## Contribution Matrix Template

| Member Name | BITS ID | Owned Component | Files / Functions | Commit / PR Links | Video Timestamps |
|---|---|---|---|---|---|
| Member 1 | | Database & Tools | `database/database.py`, `tools/*` | | 02:00–05:30 |
| Member 2 | | Privacy & Memory (V33) | `memory/privacy.py`, `memory/memory_manager.py` | | 05:30–09:00 |
| Member 3 | | Agent, Validation & ReAct | `agent/*` | | 09:00–12:30 |
| Member 4 | | UI, Evaluation & Logging | `app.py`, `api.py`, `evaluation/*` | | 12:30–16:00 |
