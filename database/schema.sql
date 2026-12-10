-- ServiceMate SQLite Schema (Group 141 - Variant V33: Electricity Customer Service + Shared Family Account)

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS accounts (
    account_id TEXT PRIMARY KEY,
    service_address TEXT NOT NULL,
    area_code TEXT NOT NULL,
    plan_name TEXT NOT NULL,
    meter_number TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ACTIVE'
);

CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    preferred_language TEXT NOT NULL DEFAULT 'en'
);

CREATE TABLE IF NOT EXISTS account_members (
    account_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    member_role TEXT NOT NULL CHECK (member_role IN ('owner', 'family_member')),
    can_view_bill INTEGER NOT NULL DEFAULT 1,
    can_submit_reading INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (account_id, customer_id),
    FOREIGN KEY (account_id) REFERENCES accounts(account_id) ON DELETE CASCADE,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS bills (
    bill_id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    billing_month TEXT NOT NULL,
    units_kwh REAL NOT NULL,
    amount_inr REAL NOT NULL,
    due_date TEXT NOT NULL,
    payment_status TEXT NOT NULL CHECK (payment_status IN ('PAID', 'UNPAID', 'OVERDUE')),
    paid_at TEXT,
    UNIQUE (account_id, billing_month),
    FOREIGN KEY (account_id) REFERENCES accounts(account_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS outages (
    outage_id TEXT PRIMARY KEY,
    area_code TEXT NOT NULL,
    area_name TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ACTIVE', 'SCHEDULED', 'RESOLVED')),
    reason TEXT NOT NULL,
    reported_at TEXT NOT NULL,
    estimated_restoration TEXT
);

CREATE TABLE IF NOT EXISTS meter_readings (
    reading_id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    reading_kwh REAL NOT NULL,
    reading_date TEXT NOT NULL,
    submitted_by TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'CUSTOMER_PORTAL',
    confirmation_id TEXT UNIQUE,
    created_at TEXT NOT NULL,
    FOREIGN KEY (account_id) REFERENCES accounts(account_id) ON DELETE CASCADE,
    FOREIGN KEY (submitted_by) REFERENCES customers(customer_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS shared_memory (
    memory_id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    fact_key TEXT NOT NULL,
    fact_value TEXT NOT NULL,
    updated_by TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (account_id, fact_key),
    FOREIGN KEY (account_id) REFERENCES accounts(account_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS private_memory (
    memory_id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id TEXT NOT NULL,
    fact_key TEXT NOT NULL,
    fact_value TEXT NOT NULL,
    consent_given INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL,
    UNIQUE (customer_id, fact_key),
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS private_history (
    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id TEXT NOT NULL,
    account_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    session_date TEXT NOT NULL,
    intent TEXT NOT NULL,
    summary TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS conversation_states (
    session_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    account_id TEXT NOT NULL,
    state_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    account_id TEXT NOT NULL,
    action TEXT NOT NULL,
    resource TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('ALLOW', 'DENY')),
    reason TEXT NOT NULL
);
