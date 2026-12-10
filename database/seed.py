"""Standalone script to initialize and seed the synthetic ServiceMate SQLite database."""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running directly as `python servicemate/database/seed.py`
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import get_settings
from database.database import DatabaseManager


def main() -> None:
    settings = get_settings()
    db = DatabaseManager(settings.db_path)
    db.reset_database()
    print(f"Initialized synthetic ServiceMate database at: {settings.db_path}")


if __name__ == "__main__":
    main()
