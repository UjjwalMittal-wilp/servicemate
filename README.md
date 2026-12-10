# ServiceMate — Electricity Customer Service Agent (Group 141, Variant V33)

**Course:** AIMLCZG521 — Conversational AI (BITS Pilani WILP)  
**Group:** 141 | **Variant:** V33  
**Domain:** Electricity Customer Service  
**Special Challenge:** Shared Family Account Isolation (`Rahul` & `Priya` on `AC101`, `Vikram` read-only on `AC101`, `Ananya` on `AC202`)

---

## 1. Setup & Installation

```bash
cd servicemate
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env
```

---

## 2. Initialize Synthetic Database

```bash
python servicemate/database/seed.py
```

This creates `servicemate/database/servicemate.db` with synthetic accounts (`AC101`, `AC202`), customers (`CUST_RAHUL`, `CUST_PRIYA`, `CUST_VIKRAM`, `CUST_ANANYA`), bills, area outages, and initial meter readings.

---

## 3. Run Automated Tests (`pytest`)

```bash
pytest servicemate/tests -v
```

This runs unit tests (`test_tools.py`, `test_privacy.py`, `test_memory.py`, `test_agent.py`) and all **34 fixed synthetic test cases** (`test_suite_32.py`).

---

## 4. Run Reproducible Evaluation & Model Comparison

```bash
# Generate unedited JSONL evaluation log at servicemate/logs/eval_logs.jsonl
python servicemate/evaluation/evaluator.py

# Run model comparison, prompt comparison, and monthly cost estimation
python servicemate/evaluation/model_comparison.py
```

To test with a live **Ollama** or **OpenAI-compatible** LLM, update `.env`:
```env
SERVICEMATE_LLM_PROVIDER=ollama
SERVICEMATE_MODEL_NAME=llama3.2:3b
```

---

## 5. Run the Application (UI & API)

**Streamlit UI:**
```bash
streamlit run servicemate/app.py
```

**FastAPI Backend:**
```bash
uvicorn servicemate.api:app --reload --port 8000
```
