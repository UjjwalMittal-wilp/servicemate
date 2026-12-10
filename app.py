"""Streamlit UI for ServiceMate (Group 141 - Variant V33: Electricity + Shared Family Account)."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st

from agent.conversation_manager import ConversationManager
from agent.llm_client import create_llm_client
from config import get_settings
from database.database import DatabaseManager

st.set_page_config(page_title="ServiceMate — Electricity Desk (V33)", layout="wide")


@st.cache_resource
def _get_manager_cached(
    llm_provider: str,
    model_name: str,
    ollama_base_url: str,
    openai_api_base: str,
    openai_api_key: str,
    db_path_str: str,
    prompt_path_str: str,
    token_budget: int,
) -> tuple[DatabaseManager, ConversationManager]:
    db = DatabaseManager(Path(db_path_str))
    db.init_schema()
    db.seed_synthetic_data()
    prompt_text = Path(prompt_path_str).read_text(encoding="utf-8")
    llm = create_llm_client(
        provider=llm_provider,
        model_name=model_name,
        ollama_base_url=ollama_base_url,
        openai_api_base=openai_api_base,
        openai_api_key=openai_api_key,
    )
    mgr = ConversationManager(db=db, llm_client=llm, system_prompt=prompt_text, token_budget=token_budget)
    return db, mgr


def get_manager() -> tuple[DatabaseManager, ConversationManager]:
    settings = get_settings()
    return _get_manager_cached(
        settings.llm_provider,
        settings.model_name,
        settings.ollama_base_url,
        settings.openai_api_base,
        settings.openai_api_key,
        str(settings.db_path),
        str(settings.prompt_path),
        settings.token_budget,
    )


db, manager = get_manager()

if "session_id" not in st.session_state:
    st.session_state.session_id = f"UI-{uuid.uuid4().hex[:8]}"
if "chat_log" not in st.session_state:
    st.session_state.chat_log = []
if "last_result" not in st.session_state:
    st.session_state.last_result = None

st.title("ServiceMate — Electricity Customer Service (Group 141, V33)")
st.caption("Shared Family Account Isolation • ReAct Tool Agent • Persistent Memory")

with st.sidebar:
    st.header("Customer & Account Simulation")
    st.caption(f"LLM: `{manager.llm_client.provider}` • `{manager.llm_client.model_name}`")
    customer_map = {
        "Rahul (AC101 Owner)": "CUST_RAHUL",
        "Priya (AC101 Family Member)": "CUST_PRIYA",
        "Vikram (AC101 Read-Only)": "CUST_VIKRAM",
        "Ananya (AC202 Owner)": "CUST_ANANYA",
    }
    cust_label = st.selectbox("Active Customer", list(customer_map.keys()))
    customer_id = customer_map[cust_label]
    account_id = st.selectbox("Target Electricity Account", ["AC101", "AC202"])
    session_date = st.text_input("Session Date", value="2026-12-09")
    simulate_failure = st.checkbox("Simulate Backend Failure (Tool Error)", value=False)

    if st.button("Reset Session"):
        with db.connect() as conn:
            conn.execute("DELETE FROM conversation_states WHERE session_id = ?", (st.session_state.session_id,))
        st.session_state.session_id = f"UI-{uuid.uuid4().hex[:8]}"
        st.session_state.chat_log = []
        st.session_state.last_result = None
        st.rerun()

    st.divider()
    st.subheader("Memory Inspection & Privacy")
    try:
        mem_info = manager.memory.describe_remembered_facts(customer_id, account_id)
        st.markdown("**Shared Account Memory** (authorized members)")
        st.json(mem_info["shared_account_memory"])
        st.markdown(f"**Private Memory** (strictly `{customer_id}`)")
        st.json(mem_info["private_customer_memory"])
        st.markdown("**Private History**")
        st.json(mem_info["recent_private_history"])
    except PermissionError as exc:
        st.error(f"Shared Account Access Denied: {exc}")
        st.markdown(f"**Private Memory** (strictly `{customer_id}`)")
        st.json(manager.memory.get_private_memory(customer_id))

    forget_key = st.text_input("Forget private fact (key or keyword)")
    if st.button("Forget Fact") and forget_key.strip():
        removed = manager.memory.forget_private_fact(customer_id, forget_key.strip())
        st.success(f"Removed {removed} matching record(s) everywhere.")
        st.rerun()

col_chat, col_status = st.columns([2, 1])

with col_chat:
    st.subheader(f"Chat — {cust_label} on {account_id}")
    for msg in st.session_state.chat_log:
        with st.chat_message(msg["role"]):
            st.write(msg["content"])

    # Explicit confirmation controls when pending
    last_res = st.session_state.last_result
    if last_res and (last_res.get("pending_confirmation") or last_res.get("pending_memory_consent")):
        st.warning("Pending Action Requires Explicit Confirmation")
        c1, c2 = st.columns(2)
        if c1.button("Confirm Action", type="primary"):
            res = manager.handle_turn(
                st.session_state.session_id, customer_id, account_id, "confirm", session_date, simulate_failure
            )
            st.session_state.chat_log.append({"role": "user", "content": "confirm"})
            st.session_state.chat_log.append({"role": "assistant", "content": res["reply"]})
            st.session_state.last_result = res
            st.rerun()
        if c2.button("Cancel Action"):
            res = manager.handle_turn(
                st.session_state.session_id, customer_id, account_id, "cancel", session_date, simulate_failure
            )
            st.session_state.chat_log.append({"role": "user", "content": "cancel"})
            st.session_state.chat_log.append({"role": "assistant", "content": res["reply"]})
            st.session_state.last_result = res
            st.rerun()

    user_input = st.chat_input("Ask about bills, outages, meter readings, or memory...")
    if user_input:
        st.session_state.chat_log.append({"role": "user", "content": user_input})
        res = manager.handle_turn(
            st.session_state.session_id, customer_id, account_id, user_input, session_date, simulate_failure
        )
        st.session_state.chat_log.append({"role": "assistant", "content": res["reply"]})
        st.session_state.last_result = res
        st.rerun()

with col_status:
    st.subheader("Agent & Tool Status")
    if st.session_state.last_result:
        res = st.session_state.last_result
        status = res["task_status"]
        if status == "COMPLETED":
            st.success(f"Status: {status}")
        elif status in {"AWAITING_CONFIRMATION", "AWAITING_CONSENT", "AWAITING_CLARIFICATION"}:
            st.warning(f"Status: {status}")
        else:
            st.error(f"Status: {status}")

        st.markdown("**Extracted Intent (Validated JSON)**")
        st.json(res["intent"])

        if res.get("react_steps"):
            st.markdown("**ReAct Loop Trace**")
            st.json(res["react_steps"])

        st.markdown("**Token Usage & Latency**")
        st.write(f"Input: {res['tokens']['input']} | Output: {res['tokens']['output']} | Latency: {res['latency_ms']} ms")
    else:
        st.info("Send a message to inspect ReAct steps, tool calls, and token usage.")

    st.divider()
    st.markdown("**Recent Authorization Audit Events**")
    st.json(manager.auth.get_audit_events(limit=5))
