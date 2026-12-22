"""Settings and planning assumptions. The ones read from the environment are listed in .env.example."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def dataset_path() -> Path:
    return ROOT / (os.environ.get("DATASET_PATH") or "data/supply_chain_dataset.xlsx")


def database_path() -> Path:
    return ROOT / (os.environ.get("DATABASE_PATH") or "data/supply.db")


# Shortages are measured over the next 7 days. Forecasts run to 14 so we can see
# when stock lasting longer than a week runs out.
SHORTAGE_DAYS = 7
FORECAST_DAYS = 14

# How much stock a warehouse keeps for its own customers, in days of its own high orders. The
# documents ask for a buffer but give no number, so these are the team's assumptions.
#   PROMISE_KEEPS_DAYS   before we promise its stock to a priority order
#   TRANSFER_KEEPS_DAYS  before it sends stock to another warehouse
PLANNING_RULES = {"PROMISE_KEEPS_DAYS": 7, "TRANSFER_KEEPS_DAYS": 14}


def planning_rules() -> dict[str, int]:
    """The rules to use when results are calculated. They are saved with the results."""
    rules = {}
    for name, usual in PLANNING_RULES.items():
        text = os.environ.get(name, "").strip() or str(usual)
        if not (text.isascii() and text.isdigit() and int(text) <= FORECAST_DAYS):
            raise ValueError(f"{name} must be a whole number of days from 0 to {FORECAST_DAYS}, not {text}.")
        rules[name] = int(text)
    return rules


# A level applies when stock lasts fewer than this many days. Agreed with the team; not from the brief.
RISK_LEVELS = [("Critical", 2), ("High", 7), ("Watch", 14)]

# Days of delay a supplier has reported, by supplier and product. Used only while the source
# document is current. We plan with the longest delay.
SUPPLIER_DELAYS = {("S201", "P101"): {"days": (8, 12), "source": "DOC-004"}}

# What a supplier has offered, with its lead time in days after it accepts an order.
SUPPLIER_OFFERS = {("S206", "P101"): {"days": (4, 9), "premium": 0.25, "sources": ["DOC-006", "DOC-019"]}}
NO_FIRM_DATE = {("S201", "P101"): ["DOC-011"]}
PURCHASE_RULES = ["DOC-003", "DOC-017"]

# What the brief says about the key product. We show it next to what the data says, and use the data.
BRIEF = {"product_id": "P101", "rise": 0.40, "supplier_id": "S201", "supplier_share": 0.35}

# Moving stock between warehouses.
TRANSFER_DAYS = 5
TRANSFER_SOURCE = "DOC-001"
STOCK_RULES = {"WH-NORTH": "DOC-007", "WH-WEST": "DOC-020"}
WEEKDAY_ONLY = {"WH-SOUTH": "DOC-008"}

# The brief and DOC-012 say "within seven days" without an exact date. DOC-012 is dated
# 27 Sep, so we read the deadline as 4 Oct at the latest.
PRIORITY_ORDER = {
    "product_id": "P101",
    "source": "DOC-012",
    "due_by": "2026-10-04",
    "due_by_is_assumed": True,
}
