# ServiceMate Architecture (Group 141 — Variant V33)

## 1. System Architecture Diagram

```mermaid
flowchart TB
    UI["Streamlit UI (app.py)"] --> CM
    API["FastAPI Backend (api.py)"] --> CM

    subgraph Core["Agent & Orchestration Layer"]
        CM["ConversationManager (agent/conversation_manager.py)"]
        IE["IntentExtractor (agent/intent_extractor.py)"]
        OV["OutputValidator (agent/output_validator.py)"]
        RL["ReActAgent (agent/react_loop.py)"]
        LLM["BaseLLMClient (agent/llm_client.py)"]
        CM --> IE --> LLM
        CM --> OV
        CM --> RL
    end

    subgraph MemoryPrivacy["Memory & Privacy Layer (V33)"]
        AUTH["AuthorizationManager (memory/privacy.py)"]
        MEM["MemoryManager (memory/memory_manager.py)"]
        RED["redact_personal_data (memory/privacy.py)"]
        CM --> MEM
        MEM --> AUTH
    end

    subgraph Tools["Validated Electricity Tools"]
        TB["check_bill (tools/bill_tools.py)"]
        TO["check_outage (tools/outage_tools.py)"]
        TM["get_meter_reading / submit_meter_reading (tools/meter_tools.py)"]
        RL --> TB
        RL --> TO
        RL --> TM
        TB --> AUTH
        TM --> AUTH
    end

    subgraph Storage["SQLite Persistence (database/database.py)"]
        DB[("servicemate.db (schema.sql)")]
        TB --> DB
        TO --> DB
        TM --> DB
        MEM --> DB
        AUTH --> DB
        CM --> DB
    end

    subgraph Eval["Evaluation & Logging"]
        EV["evaluator.py / model_comparison.py"]
        LOG["EvaluationLogger -> eval_logs.jsonl"]
        EV --> CM
        EV --> LOG
        LOG --> RED
    end
```

## 2. Key Design Choices & Alternatives Rejected

1. **External Conversation State in SQLite (`conversation_states`)** instead of in-memory Python dicts: enables interrupted multi-step tasks (e.g., pending meter-reading confirmation) to survive program restarts.
2. **Code-Level Privacy & Authorization (`AuthorizationManager`)** instead of prompt-only instructions: enforces shared family account membership (`AC101`: Rahul, Priya, Vikram) and isolates private memory/history strictly by `customer_id`, with `audit_events` logging every `ALLOW`/`DENY`.
3. **Controlled ReAct Loop (`ReActAgent`)** instead of free-form LLM SQL generation: the LLM only outputs validated Pydantic JSON (`ExtractedIntent`); all database reads/writes go through typed, idempotent tools.
4. **Modular `BaseLLMClient`** (`DeterministicLLMClient`, `OllamaLLMClient`, `OpenAICompatibleLLMClient`): allows switching models and running deterministic CI tests without changing business logic.
