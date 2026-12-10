"""Shared pytest fixtures for ServiceMate."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

SERVICEMATE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICEMATE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICEMATE_DIR))

from agent.conversation_manager import ConversationManager
from agent.llm_client import DeterministicLLMClient
from database.database import DatabaseManager
from memory.memory_manager import MemoryManager
from memory.privacy import AuthorizationManager


@pytest.fixture
def db(tmp_path: Path) -> DatabaseManager:
    """Create a fresh isolated SQLite database seeded with synthetic data."""
    db_file = tmp_path / "test_servicemate.db"
    manager = DatabaseManager(db_file)
    manager.init_schema()
    manager.seed_synthetic_data()
    return manager


@pytest.fixture
def auth(db: DatabaseManager) -> AuthorizationManager:
    return AuthorizationManager(db)


@pytest.fixture
def memory(db: DatabaseManager, auth: AuthorizationManager) -> MemoryManager:
    return MemoryManager(db, auth)


@pytest.fixture
def conv_manager(db: DatabaseManager) -> ConversationManager:
    prompt = (SERVICEMATE_DIR / "prompts" / "system_prompt.txt").read_text(encoding="utf-8")
    llm = DeterministicLLMClient("deterministic-v1")
    return ConversationManager(db=db, llm_client=llm, system_prompt=prompt)
