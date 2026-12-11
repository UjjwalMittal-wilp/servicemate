# ServiceMate — Step-by-Step Solo Demo Video Script (12–15 Minutes)

**Course:** AIMLCZG521 — Conversational AI | **Group:** 141 | **Variant:** V33  
**GitHub:** https://github.com/UjjwalMittal-wilp/servicemate  
**Target Length:** ~13–15 minutes (meets the 12–20 minute requirement)

> **Before Recording:** Open 3 windows ready to switch between:
> 1. **VS Code / Terminal** at `E:\BITS\Sem 3\Conv AI`
> 2. **Browser Tab 1:** GitHub repo (`https://github.com/UjjwalMittal-wilp/servicemate`, showing commits & `assignment-1` tag)
> 3. **Browser Tab 2:** Streamlit UI (will open at `http://localhost:8501`)

---

## Part 1: Intro & Launching the Application [00:00 – 02:00]
**On Screen:** Show `README.md` / terminal, then launch the app.

1. **Say:**
   > "Hi, I'm Ujjwal Mittal (`2025aa05626`) from Group 141. Our assigned variant is **V33**: **Electricity Customer Service** with the **Shared Family Account** special challenge. Today I'll walk through the architecture, launch ServiceMate live, demonstrate all required scenarios, show my GitHub commits, and run the automated test and evaluation suite."
2. **Run in Terminal:**
   ```powershell
   python servicemate/database/seed.py
   streamlit run servicemate/app.py
   ```
3. **Show:** Browser opens `http://localhost:8501` — point out the sidebar (**Active Customer**, **Target Electricity Account**, **Memory Inspection & Privacy**), the chat area, and the **Agent & Tool Status** panel.

---

## Part 2: GitHub Commits & Architecture Overview [02:00 – 04:00]
**On Screen:** Switch to GitHub (`https://github.com/UjjwalMittal-wilp/servicemate`) and `servicemate/docs/architecture.md`.

1. **Show Commits:** Open the **Commits** page on GitHub and point to your commits and the `assignment-1` tag.
2. **Explain 1 Design Decision:**
   > "A key design decision was keeping **conversation state and privacy enforcement in code and SQLite** rather than inside the LLM prompt. The LLM only outputs validated Pydantic JSON (`ExtractedIntent`), while `AuthorizationManager` checks the `account_members` table before any tool reads or writes `servicemate.db`."

---

## Part 3: Scenario 1 — Confirmation Before a Data Change (Task 7c) [04:00 – 06:30]
**On Screen:** Streamlit UI (`http://localhost:8501`).

1. **Set Sidebar:**
   - **Active Customer:** `Rahul (AC101 Owner)`
   - **Target Electricity Account:** `AC101`
   - **Simulate Backend Failure:** Unchecked
2. **Type in Chat:** `Check my previous meter reading and submit 4950 kWh`
3. **Point Out on Screen:**
   - Right panel shows **`Status: AWAITING_CONFIRMATION`**.
   - Expand **ReAct Loop Trace** to show Step 1 called `get_meter_reading(AC101)` (`4862.0 kWh`) before requesting confirmation.
   - Warning banner appears with **Confirm Action** / **Cancel Action** buttons — *nothing has been written to SQLite yet*.
4. **Click:** **Confirm Action**
5. **Point Out on Screen:**
   - **`Status: COMPLETED`**, reply confirms `4950.0 kWh` recorded with a `Confirmation ID` (which also enforces idempotency).
6. **Bonus Quick Check (Business Rule):** Type `Submit meter reading 4500 kWh for AC101` → show **`Status: BUSINESS_RULE_VIOLATION`** (rejected because `4500 < 4950`).

---

## Part 4: Scenario 2 — Recovery from a Failure (Task 7c) [06:30 – 08:00]
**On Screen:** Streamlit UI.

1. **In Sidebar:** Check **`Simulate Backend Failure (Tool Error)`**.
2. **Type in Chat:** `Check my November 2026 bill for AC101`
3. **Point Out on Screen:**
   - **`Status: FAILED`**.
   - ServiceMate responds honestly: *"I could not complete your request: Electricity backend service temporarily unavailable (simulated)."*
   - Emphasize: **No bill amount is fabricated**, and `execute_with_retry` stops after bounded retries.
4. **In Sidebar:** Uncheck **`Simulate Backend Failure (Tool Error)`**.

---

## Part 5: Scenario 3 — Shared Family Account Isolation (Special Challenge V33) [08:00 – 10:00]
**On Screen:** Streamlit UI.

1. **Rahul (`CUST_RAHUL`) on `AC101`:**
   - Type: `I prefer SMS alerts after 6 PM` → click **Confirm Action**.
   - Point to Sidebar **Memory Inspection & Privacy**:
     - **Shared Account Memory:** `42 Lotus Residency, Sector 14, Bengaluru`, `Residential Smart ToD`.
     - **Private Memory (`CUST_RAHUL`):** shows Rahul's SMS preference.
2. **Switch to Priya (`Priya (AC101 Family Member)`) on `AC101`:**
   - Click **Reset Session**.
   - Type: `What do you remember about me?`
   - **Point Out:** Priya sees the **exact same Shared Account Memory** for `AC101`, but **Priya's Private Memory & Private History do NOT contain Rahul's SMS preference**.
3. **Unauthorized Edge Case + Audit Trail:**
   - Select `Rahul (AC101 Owner)` and change **Target Electricity Account** to `AC202` (Ananya's account).
   - **Point Out:** Sidebar shows **Shared Account Access Denied**, and **Recent Authorization Audit Events** (bottom-right) logs a **`DENY`** record.

---

## Part 6: Scenario 4 — Memory After a Restart & Forget Everywhere (Task 7c) [10:00 – 12:00]
**On Screen:** Terminal + Streamlit UI.

1. **Restart the App Live:**
   - Go to Terminal, press `Ctrl+C` to stop Streamlit.
   - Re-run: `streamlit run servicemate/app.py` (proves fresh process restart).
2. **In Browser (Rahul on `AC101`):**
   - Type: `What do you remember about me?`
   - **Point Out:** Rahul's `SMS alerts after 6 PM` preference is still remembered from SQLite.
3. **Test Forgetting:**
   - Type: `Forget preferred_contact`
   - **Point Out:** Reply confirms deletion, and **Private Memory (`CUST_RAHUL`)** in the sidebar is now empty (`{}`).

---

## Part 7: Automated Tests, Evaluation & Technical Problem Solved [12:00 – 14:30]
**On Screen:** Terminal (`E:\BITS\Sem 3\Conv AI`).

1. **Run Automated Tests:**
   ```powershell
   pytest servicemate/tests -v
   ```
   - **Point Out:** **56 passed** (unit tests for tools, privacy/V33 isolation, cross-session memory/restart recovery, output validation, and all **34 fixed test cases** `TC01–TC34`).
2. **Show Evaluation & Model Comparison:**
   ```powershell
   python servicemate/evaluation/model_comparison.py
   ```
   - Mention your real LLM comparison (`deterministic-v1`: `100%` vs `google/gemma-4-e4b`: `64.71%` pass rate, `7.02×` higher output tokens) and prompt compression savings (`$11.63 → $2.84/month`).
3. **Describe 1 Technical Problem Solved:**
   > "During testing, `TestClient(app)` in `test_agent.py` hung on Windows due to `anyio`'s blocking portal inside our test runner, and `google/gemma-4-e4b` occasionally wrapped JSON in markdown fences or misrouted multi-step intents. I solved the test hang by invoking the FastAPI route handlers directly in `test_fastapi_endpoints_smoke`, and built `OutputValidator.validate_and_recover()` to strip fences, align tool names, and enforce confirmation rules in code."
4. **Wrap-Up:**
   > "That concludes the walkthrough of ServiceMate for Group 141, Variant V33. Thank you!"
