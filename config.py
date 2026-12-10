"""Configuration settings for ServiceMate (Group 141, Variant V33)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent


def _load_env_if_not_testing() -> None:
    """Load .env from the servicemate directory when not running under pytest."""
    if "PYTEST_CURRENT_TEST" not in os.environ:
        load_dotenv(BASE_DIR / ".env")


@dataclass
class Settings:
    """Runtime settings loaded from environment variables with safe defaults."""

    llm_provider: str = field(default_factory=lambda: os.getenv("SERVICEMATE_LLM_PROVIDER", "deterministic"))
    model_name: str = field(default_factory=lambda: os.getenv("SERVICEMATE_MODEL_NAME", "deterministic-v1"))
    ollama_base_url: str = field(default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))
    ollama_model: str = field(default_factory=lambda: os.getenv("OLLAMA_MODEL", "llama3.2:3b"))
    openai_api_base: str = field(default_factory=lambda: os.getenv("OPENAI_API_BASE", "https://api.openai.com/v1"))
    openai_api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    openai_model: str = field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4o-mini"))

    db_path: Path = field(
        default_factory=lambda: Path(
            os.getenv("SERVICEMATE_DB_PATH", str(BASE_DIR / "database" / "servicemate.db"))
        )
    )
    log_path: Path = field(
        default_factory=lambda: Path(
            os.getenv("SERVICEMATE_LOG_PATH", str(BASE_DIR / "logs" / "eval_logs.jsonl"))
        )
    )
    prompt_path: Path = BASE_DIR / "prompts" / "system_prompt.txt"
    prompt_v1_path: Path = BASE_DIR / "prompts" / "system_prompt_v1.txt"

    token_budget: int = field(default_factory=lambda: int(os.getenv("SERVICEMATE_TOKEN_BUDGET", "3000")))
    reply_reserve_tokens: int = 400
    max_react_steps: int = field(default_factory=lambda: int(os.getenv("SERVICEMATE_MAX_REACT_STEPS", "6")))
    max_retries: int = field(default_factory=lambda: int(os.getenv("SERVICEMATE_MAX_RETRIES", "2")))


def get_settings() -> Settings:
    """Load .env (outside pytest) and return a fresh Settings instance."""
    _load_env_if_not_testing()
    return Settings()
