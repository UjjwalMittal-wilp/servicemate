# ServiceMate Demo Video Walkthrough Script (12–20 Minutes)

**Target Duration:** ~16 minutes (2 min intro/wrap-up + ~3.5 min per student)

1. **[00:00–01:30] Shared Intro & Launch:**
   - Introduce Group 141, Variant V33 (Electricity Customer Service + Shared Family Account).
   - Run `python servicemate/database/seed.py` and `streamlit run servicemate/app.py`.
2. **[01:30–05:00] Member 1 — Database & Electricity Tools:**
   - Show GitHub commits for `database/schema.sql` & `tools/*`.
   - Demo `check_bill`, `check_outage`, `get_meter_reading`, and `submit_meter_reading` business-rule rejection (e.g., `4500 kWh` < previous `4862 kWh`).
3. **[05:00–08:30] Member 2 — Shared Family Account & Privacy (V33):**
   - Show GitHub commits for `memory/privacy.py` & `memory/memory_manager.py`.
   - Demo Rahul & Priya sharing `AC101` facts while keeping private preferences isolated; demo `Ananya` (`AC202`) access denied + `audit_events` log; demo consent + `"What do you remember about me?"` + `"Forget ..."`.
4. **[08:30–12:00] Member 3 — Structured Output & ReAct Loop:**
   - Show GitHub commits for `agent/*`.
   - Demo multi-step ReAct trace (`get_meter_reading` -> confirmation gate -> `submit_meter_reading`) and restart recovery.
5. **[12:00–15:30] Member 4 — UI, Evaluation & Failure Recovery:**
   - Show GitHub commits for `app.py`, `api.py`, `evaluation/*`.
   - Demo simulated backend failure (honest error, no fabricated success), run `pytest servicemate/tests -v` and `python servicemate/evaluation/evaluator.py`.
6. **[15:30–16:00] Wrap-up:** Summary of results and repository tag `assignment-1`.
