"""Tests for cross-session memory, update/forget, short-term strategies, token budget, and restart recovery."""

from __future__ import annotations

from pathlib import Path

from agent.conversation_manager import ConversationManager
from agent.llm_client import DeterministicLLMClient
from database.database import DatabaseManager


def test_memory_requires_consent_before_saving(memory):
    saved = memory.set_private_memory("CUST_RAHUL", "preferred_contact", "SMS", consent_given=False)
    assert saved is False
    assert memory.get_private_memory("CUST_RAHUL") == {}


def test_three_sessions_different_dates_update_and_forget_across_restart(tmp_path: Path):
    db_file = tmp_path / "restart_mem.db"
    prompt = (Path(__file__).resolve().parents[1] / "prompts" / "system_prompt.txt").read_text(encoding="utf-8")

    # Session 1 (2026-12-01): Rahul saves preference with consent
    db1 = DatabaseManager(db_file)
    db1.init_schema()
    db1.seed_synthetic_data()
    mgr1 = ConversationManager(db1, DeterministicLLMClient(), prompt)
    r1 = mgr1.handle_turn("S-DAY1", "CUST_RAHUL", "AC101", "I prefer SMS alerts", session_date="2026-12-01")
    assert r1["task_status"] == "AWAITING_CONSENT"
    r1_conf = mgr1.handle_turn("S-DAY1", "CUST_RAHUL", "AC101", "confirm", session_date="2026-12-01")
    assert r1_conf["task_status"] == "COMPLETED"

    # Simulate fresh program restart on Session 2 (2026-12-05): Rahul updates preference
    db2 = DatabaseManager(db_file)
    mgr2 = ConversationManager(db2, DeterministicLLMClient(), prompt)
    mgr2.handle_turn("S-DAY5", "CUST_RAHUL", "AC101", "I prefer email alerts now", session_date="2026-12-05")
    mgr2.handle_turn("S-DAY5", "CUST_RAHUL", "AC101", "confirm", session_date="2026-12-05")
    mem_after_update = mgr2.memory.get_private_memory("CUST_RAHUL")
    assert mem_after_update["preferred_contact"] == "I prefer email alerts now"

    # Simulate fresh program restart on Session 3 (2026-12-09): Rahul forgets preference
    db3 = DatabaseManager(db_file)
    mgr3 = ConversationManager(db3, DeterministicLLMClient(), prompt)
    r3 = mgr3.handle_turn("S-DAY9", "CUST_RAHUL", "AC101", "Forget preferred_contact", session_date="2026-12-09")
    assert "forgotten" in r3["reply"].lower()
    assert mgr3.memory.get_private_memory("CUST_RAHUL") == {}


def test_interrupted_confirmation_survives_program_restart(tmp_path: Path):
    db_file = tmp_path / "restart_task.db"
    prompt = (Path(__file__).resolve().parents[1] / "prompts" / "system_prompt.txt").read_text(encoding="utf-8")

    # Process 1: user initiates meter reading submission -> paused awaiting confirmation
    db1 = DatabaseManager(db_file)
    db1.init_schema()
    db1.seed_synthetic_data()
    mgr1 = ConversationManager(db1, DeterministicLLMClient(), prompt)
    res1 = mgr1.handle_turn("S-RESTART", "CUST_RAHUL", "AC101", "Submit meter reading 4940 kWh for AC101")
    assert res1["task_status"] == "AWAITING_CONFIRMATION"

    # Process 2 (fresh ConversationManager + DatabaseManager): user confirms
    db2 = DatabaseManager(db_file)
    mgr2 = ConversationManager(db2, DeterministicLLMClient(), prompt)
    res2 = mgr2.handle_turn("S-RESTART", "CUST_RAHUL", "AC101", "confirm")
    assert res2["task_status"] == "COMPLETED"
    assert "4940.0 kWh" in res2["reply"]


def test_short_term_memory_strategies_and_token_budget(memory):
    msgs = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"Turn {i} message about electricity"} for i in range(10)]
    win = memory.apply_sliding_window(msgs, window_size=4)
    summ = memory.apply_summarized_history(msgs, max_recent=2)
    assert len(win) == 4
    assert len(summ) == 3
    assert "Earlier conversation summary:" in summ[0]["content"]

    budget = memory.fit_to_token_budget(
        system_prompt="System " * 50,
        memory_text="Memory " * 40,
        history_messages=msgs,
        user_message="Check my bill",
        total_budget=250,
        reply_reserve=50,
    )
    assert budget["used_tokens"] <= budget["available_tokens"]
    assert len(budget["cut_items"]) > 0
