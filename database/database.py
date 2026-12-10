"""SQLite database repository and synthetic data initialization for ServiceMate."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


class DatabaseManager:
    """Manages SQLite connections, schema initialization, and synthetic seeding."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Yield a SQLite connection with foreign keys and Row factory enabled."""
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        """Create all tables if they do not exist."""
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        with self.connect() as conn:
            conn.executescript(schema_sql)

    def reset_database(self) -> None:
        """Drop and recreate the database file cleanly."""
        if self.db_path.exists():
            self.db_path.unlink()
        self.init_schema()
        self.seed_synthetic_data()

    def seed_synthetic_data(self) -> None:
        """Populate synthetic electricity customer service data (idempotent)."""
        with self.connect() as conn:
            # Accounts
            accounts = [
                (
                    "AC101",
                    "42 Lotus Residency, Sector 14, Bengaluru",
                    "AREA_BLR_14",
                    "Residential Smart ToD",
                    "MTR-8841",
                    "ACTIVE",
                ),
                (
                    "AC202",
                    "18 Palm Grove, Indiranagar, Bengaluru",
                    "AREA_BLR_08",
                    "Residential Standard",
                    "MTR-9920",
                    "ACTIVE",
                ),
            ]
            conn.executemany(
                """
                INSERT OR IGNORE INTO accounts
                    (account_id, service_address, area_code, plan_name, meter_number, status)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                accounts,
            )

            # Synthetic customers
            customers = [
                ("CUST_RAHUL", "Rahul", "en"),
                ("CUST_PRIYA", "Priya", "en"),
                ("CUST_ANANYA", "Ananya", "en"),
                ("CUST_VIKRAM", "Vikram", "en"),
            ]
            conn.executemany(
                """
                INSERT OR IGNORE INTO customers (customer_id, name, preferred_language)
                VALUES (?, ?, ?)
                """,
                customers,
            )

            # Shared family account membership
            # AC101 is shared by Rahul (owner), Priya (family_member), and Vikram (read-only family_member)
            # AC202 belongs exclusively to Ananya
            members = [
                ("AC101", "CUST_RAHUL", "owner", 1, 1),
                ("AC101", "CUST_PRIYA", "family_member", 1, 1),
                ("AC101", "CUST_VIKRAM", "family_member", 1, 0),
                ("AC202", "CUST_ANANYA", "owner", 1, 1),
            ]
            conn.executemany(
                """
                INSERT OR IGNORE INTO account_members
                    (account_id, customer_id, member_role, can_view_bill, can_submit_reading)
                VALUES (?, ?, ?, ?, ?)
                """,
                members,
            )

            # Synthetic bills
            bills = [
                ("BILL-101-09", "AC101", "2026-09", 280.0, 2140.0, "2026-10-15", "PAID", "2026-10-10"),
                ("BILL-101-10", "AC101", "2026-10", 315.0, 2480.0, "2026-11-15", "PAID", "2026-11-12"),
                ("BILL-101-11", "AC101", "2026-11", 342.0, 2790.0, "2026-12-15", "UNPAID", None),
                ("BILL-202-11", "AC202", "2026-11", 410.0, 3520.0, "2026-12-01", "OVERDUE", None),
            ]
            conn.executemany(
                """
                INSERT OR IGNORE INTO bills
                    (bill_id, account_id, billing_month, units_kwh, amount_inr, due_date, payment_status, paid_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                bills,
            )

            # Synthetic outages
            outages = [
                (
                    "OUT-101",
                    "AREA_BLR_14",
                    "Sector 14, Bengaluru",
                    "ACTIVE",
                    "Feeder transformer maintenance",
                    "2026-12-09T14:00:00",
                    "2026-12-09T19:30:00",
                ),
                (
                    "OUT-102",
                    "AREA_BLR_08",
                    "Indiranagar, Bengaluru",
                    "RESOLVED",
                    "Line fault cleared",
                    "2026-12-08T09:00:00",
                    "2026-12-08T11:15:00",
                ),
                (
                    "OUT-103",
                    "AREA_BLR_01",
                    "Koramangala, Bengaluru",
                    "SCHEDULED",
                    "Planned substation upgrade",
                    "2026-12-09T10:00:00",
                    "2026-12-10T06:00:00",
                ),
            ]
            conn.executemany(
                """
                INSERT OR IGNORE INTO outages
                    (outage_id, area_code, area_name, status, reason, reported_at, estimated_restoration)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                outages,
            )

            # Initial meter readings (only seed if table is empty to preserve submitted readings)
            count = conn.execute("SELECT COUNT(*) FROM meter_readings").fetchone()[0]
            if count == 0:
                readings = [
                    ("AC101", 4520.0, "2026-10-31", "CUST_RAHUL", "SMART_METER", "SEED-101-10", "2026-10-31T23:59:00"),
                    ("AC101", 4862.0, "2026-11-30", "CUST_RAHUL", "SMART_METER", "SEED-101-11", "2026-11-30T23:59:00"),
                    ("AC202", 7100.0, "2026-11-30", "CUST_ANANYA", "SMART_METER", "SEED-202-11", "2026-11-30T23:59:00"),
                ]
                conn.executemany(
                    """
                    INSERT INTO meter_readings
                        (account_id, reading_kwh, reading_date, submitted_by, source, confirmation_id, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    readings,
                )

            # Initial shared account memory for AC101 & AC202
            shared_facts = [
                ("AC101", "service_address", "42 Lotus Residency, Sector 14, Bengaluru", "SYSTEM", "2026-11-01T00:00:00"),
                ("AC101", "plan_name", "Residential Smart ToD", "SYSTEM", "2026-11-01T00:00:00"),
                ("AC101", "area_code", "AREA_BLR_14", "SYSTEM", "2026-11-01T00:00:00"),
                ("AC202", "service_address", "18 Palm Grove, Indiranagar, Bengaluru", "SYSTEM", "2026-11-01T00:00:00"),
                ("AC202", "plan_name", "Residential Standard", "SYSTEM", "2026-11-01T00:00:00"),
                ("AC202", "area_code", "AREA_BLR_08", "SYSTEM", "2026-11-01T00:00:00"),
            ]
            conn.executemany(
                """
                INSERT OR IGNORE INTO shared_memory
                    (account_id, fact_key, fact_value, updated_by, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                shared_facts,
            )
