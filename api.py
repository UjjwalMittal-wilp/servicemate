"""FastAPI backend for ServiceMate (Group 141 - Variant V33)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from agent.conversation_manager import ConversationManager
from agent.llm_client import create_llm_client
from config import get_settings
from database.database import DatabaseManager

settings = get_settings()
db = DatabaseManager(settings.db_path)
db.init_schema()
db.seed_synthetic_data()

system_prompt = settings.prompt_path.read_text(encoding="utf-8")
llm_client = create_llm_client(
    provider=settings.llm_provider,
    model_name=settings.model_name,
    ollama_base_url=settings.ollama_base_url,
    openai_api_base=settings.openai_api_base,
    openai_api_key=settings.openai_api_key,
)
manager = ConversationManager(
    db=db,
    llm_client=llm_client,
    system_prompt=system_prompt,
    token_budget=settings.token_budget,
)

app = FastAPI(title="ServiceMate API (V33)", version="1.0.0")


class ChatRequest(BaseModel):
    session_id: str
    customer_id: str
    account_id: str
    message: str
    session_date: str = "2026-12-09"
    simulate_backend_failure: bool = False


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "variant": "V33", "domain": "electricity_customer_service"}


@app.post("/chat")
def chat(req: ChatRequest) -> dict:
    return manager.handle_turn(
        session_id=req.session_id,
        customer_id=req.customer_id,
        account_id=req.account_id,
        user_message=req.message,
        session_date=req.session_date,
        simulate_backend_failure=req.simulate_backend_failure,
    )


@app.get("/memory/{customer_id}/{account_id}")
def get_memory(customer_id: str, account_id: str) -> dict:
    try:
        info = manager.memory.describe_remembered_facts(customer_id, account_id)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    info["audit_events"] = manager.auth.get_audit_events(account_id=account_id, limit=20)
    return info


@app.delete("/memory/{customer_id}/{fact_key}")
def forget_memory(customer_id: str, fact_key: str) -> dict:
    removed = manager.memory.forget_private_fact(customer_id, fact_key)
    return {"customer_id": customer_id, "fact_key": fact_key, "removed_records": removed}


@app.post("/session/reset/{session_id}")
def reset_session(session_id: str) -> dict:
    with db.connect() as conn:
        conn.execute("DELETE FROM conversation_states WHERE session_id = ?", (session_id,))
    return {"session_id": session_id, "status": "reset"}
