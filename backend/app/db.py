"""SQLite schema and connections."""

import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE demand_inventory (
    date TEXT NOT NULL,
    product_id TEXT NOT NULL,
    warehouse_id TEXT NOT NULL,
    customer_orders INTEGER,             -- NULL means missing, never zero
    units_sold INTEGER NOT NULL,
    opening_stock INTEGER NOT NULL,
    units_received INTEGER,              -- NULL means missing, never zero
    closing_stock INTEGER NOT NULL,
    unit_price_inr REAL NOT NULL,
    promotion_flag INTEGER NOT NULL,
    notes TEXT,
    PRIMARY KEY (date, product_id, warehouse_id)
);
CREATE TABLE purchase_orders (
    po_id TEXT PRIMARY KEY,
    supplier_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    warehouse_id TEXT NOT NULL,
    order_date TEXT NOT NULL,
    promised_date TEXT NOT NULL,
    actual_delivery_date TEXT,
    ordered_units INTEGER NOT NULL,
    delivered_units INTEGER,
    unit_cost_inr REAL NOT NULL,
    delivery_status TEXT NOT NULL,
    supplier_notice_ref TEXT
);
CREATE TABLE documents (
    document_id TEXT PRIMARY KEY,
    document_type TEXT NOT NULL,
    title TEXT NOT NULL,
    effective_date TEXT NOT NULL,
    product_or_supplier TEXT NOT NULL,
    status TEXT NOT NULL,
    document_text TEXT NOT NULL
);
CREATE TABLE data_issues (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL,
    record TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE TABLE brief_checks (
    product_id TEXT NOT NULL,
    position INTEGER NOT NULL,
    brief TEXT NOT NULL,                 -- what the brief says
    data TEXT NOT NULL,                  -- what the supplied data says
    PRIMARY KEY (product_id, position)
);
CREATE TABLE analysis_run (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    as_of TEXT NOT NULL,
    method TEXT NOT NULL,
    weekly_right INTEGER NOT NULL,       -- past weeks where the usual delivery came on the expected day
    weekly_checked INTEGER NOT NULL,
    weekly_size_error REAL NOT NULL,
    dataset_sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE settings (
    name TEXT PRIMARY KEY,               -- planning rules used for these results
    value INTEGER NOT NULL
);
CREATE TABLE forecasts (
    product_id TEXT NOT NULL,
    warehouse_id TEXT NOT NULL,
    date TEXT NOT NULL,
    units REAL NOT NULL,
    low REAL NOT NULL,
    high REAL NOT NULL,
    PRIMARY KEY (product_id, warehouse_id, date)
);
CREATE TABLE jumps (
    product_id TEXT PRIMARY KEY,
    ratio REAL NOT NULL                  -- last 7 days divided by the 28 days before
);
CREATE TABLE forecast_cases (
    product_id TEXT NOT NULL,
    warehouse_id TEXT NOT NULL,
    name TEXT NOT NULL,
    date TEXT NOT NULL,
    units REAL NOT NULL,
    PRIMARY KEY (product_id, warehouse_id, name, date)
);
CREATE TABLE case_results (
    product_id TEXT NOT NULL,
    warehouse_id TEXT NOT NULL,
    name TEXT NOT NULL,
    expected_orders REAL NOT NULL,
    short_units REAL NOT NULL,
    days_of_stock REAL,
    lasts_through TEXT,
    level TEXT NOT NULL,
    PRIMARY KEY (product_id, warehouse_id, name)
);
CREATE TABLE backtest_errors (
    method TEXT NOT NULL,
    week TEXT NOT NULL,                  -- first day of the week that was predicted
    product_id TEXT NOT NULL,
    abs_error REAL NOT NULL,
    error REAL NOT NULL,                 -- positive means the forecast was too high
    actual REAL NOT NULL,
    PRIMARY KEY (method, week, product_id)
);
CREATE TABLE range_checks (
    week TEXT NOT NULL,
    product_id TEXT NOT NULL,
    inside INTEGER NOT NULL,
    checked INTEGER NOT NULL,
    PRIMARY KEY (week, product_id)
);
CREATE TABLE risk_results (
    product_id TEXT NOT NULL,
    warehouse_id TEXT NOT NULL,
    stock INTEGER NOT NULL,
    expected_orders REAL NOT NULL,
    expected_low REAL NOT NULL,
    expected_high REAL NOT NULL,
    short_units REAL NOT NULL,
    short_low REAL NOT NULL,
    short_high REAL NOT NULL,
    short_value_inr REAL NOT NULL,
    days_of_stock REAL,                  -- NULL means longer than the forecast
    lasts_through TEXT,                  -- last day fully covered; NULL if none or beyond the forecast
    level TEXT NOT NULL,
    PRIMARY KEY (product_id, warehouse_id)
);
CREATE TABLE undelivered_orders (
    po_id TEXT PRIMARY KEY,
    supplier_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    warehouse_id TEXT NOT NULL,
    promised_date TEXT NOT NULL,
    ordered_units INTEGER NOT NULL,
    status TEXT NOT NULL,
    expected_from TEXT,
    expected_by TEXT,                    -- NULL means we do not count this order
    expected_units REAL,
    note TEXT NOT NULL,
    source TEXT
);
CREATE TABLE supply_results (
    product_id TEXT NOT NULL,
    warehouse_id TEXT NOT NULL,
    supply TEXT NOT NULL,                -- none, orders or weekly
    short_units REAL NOT NULL,
    days_of_stock REAL,
    lasts_through TEXT,
    level TEXT NOT NULL,
    PRIMARY KEY (product_id, warehouse_id, supply)
);
CREATE TABLE supply_arrivals (
    product_id TEXT NOT NULL,
    warehouse_id TEXT NOT NULL,
    supply TEXT NOT NULL,
    date TEXT NOT NULL,
    units REAL NOT NULL,
    PRIMARY KEY (product_id, warehouse_id, supply, date)
);
CREATE TABLE runway_bars (
    product_id TEXT NOT NULL,
    warehouse_id TEXT NOT NULL,
    supply TEXT NOT NULL,
    start_day REAL NOT NULL,             -- 0 is the end of today
    end_day REAL NOT NULL,
    sure INTEGER NOT NULL,               -- 1 if today's stock covers it even when orders are high
    PRIMARY KEY (product_id, warehouse_id, supply, start_day)
);
CREATE TABLE options (
    product_id TEXT NOT NULL,
    position INTEGER NOT NULL,
    kind TEXT NOT NULL,                  -- transfer, wait, offer, order or chase
    title TEXT NOT NULL,
    units INTEGER,                       -- NULL if the planner or supplier decides; 0 if not possible
    arrives_from TEXT,
    arrives_by TEXT,
    firm INTEGER NOT NULL,               -- 1 if company policy sets the time; 0 if it is only likely
    in_time TEXT,                        -- yes, maybe or no, for the priority order only
    extra_cost TEXT NOT NULL,
    check_first TEXT NOT NULL,
    supplier_id TEXT,
    origin TEXT,
    sources TEXT NOT NULL,
    PRIMARY KEY (product_id, position)
);
CREATE TABLE next_steps (
    product_id TEXT NOT NULL,
    position INTEGER NOT NULL,
    step TEXT NOT NULL,
    sources TEXT NOT NULL,
    PRIMARY KEY (product_id, position)
);
CREATE TABLE promise_limits (
    product_id TEXT NOT NULL,
    warehouse_id TEXT NOT NULL,
    due_by TEXT NOT NULL,
    own_sure INTEGER NOT NULL,           -- "sure" leaves out doubtful stock
    own_max INTEGER NOT NULL,
    transfer_sure INTEGER NOT NULL,
    transfer_max INTEGER NOT NULL,
    origins TEXT NOT NULL,
    send_by TEXT,                        -- NULL if a transfer would come too late
    weekend_source TEXT,                 -- rule that applies if it can only arrive at a weekend
    PRIMARY KEY (product_id, warehouse_id, due_by)
);
"""

TABLES = re.findall(r"CREATE TABLE (\w+)", SCHEMA)


@contextmanager
def rebuild(path: Path) -> Iterator[sqlite3.Connection]:
    """Replace every table in one step. If anything fails inside the block, the old data stays."""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None)
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            for table in TABLES:
                conn.execute(f"DROP TABLE IF EXISTS {table}")
            for statement in re.findall(r"CREATE TABLE .*?\n\);", SCHEMA, re.DOTALL):
                conn.execute(statement)
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()


def connect_readonly(path: Path) -> sqlite3.Connection:
    """Open for reading. Raises sqlite3.OperationalError if the file does not exist."""
    # FastAPI may open and use a connection in different threads. Each request has its own
    # connection and uses it one step at a time, so this is safe.
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def settings(conn: sqlite3.Connection) -> dict[str, int]:
    """The planning rules these results were calculated with, which may differ from today's environment."""
    return {row["name"]: row["value"] for row in conn.execute("SELECT name, value FROM settings")}
