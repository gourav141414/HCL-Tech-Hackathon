"""A tiny workbook with known answers, so tests never need or touch the real data."""

import os
import shutil

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import config, pipeline
from app.api import app

for name in config.PLANNING_RULES:  # tests use the usual rules, whatever is set in .env
    os.environ.pop(name, None)

# 13 full weeks, so every weekday appears equally often
DAYS = pd.date_range(end="2026-09-28", periods=91).strftime("%Y-%m-%d")


def make_sheets() -> dict[str, pd.DataFrame]:
    """P108 is empty, P101 has plenty in one warehouse. Orders are 10 a day everywhere."""
    demand = []
    for product, warehouse, closing in [
        ("P101", "WH-NORTH", 500), ("P101", "WH-WEST", 95), ("P108", "WH-NORTH", 0), ("P108", "WH-WEST", 15),
    ]:
        for back, date in enumerate(reversed(DAYS)):
            stock = closing + 10 * back
            demand.append([date, product, warehouse, 10, 10, stock + 10, 0, stock, 100, 0, None])
    orders = [
        ["PO1", "S201", "P101", "WH-WEST", "2026-09-15", "2026-09-21", None, 50, None, 430.0, "Open", "DOC-004"],
        ["PO2", "S204", "P108", "WH-WEST", "2026-08-01", "2026-08-10", None, 40, None, 647.0, "Unconfirmed", None],
        ["PO3", "S201", "P101", "WH-WEST", "2026-09-11", "2026-09-18", "2026-09-28", 30, 30, 430.0, "Delivered late", None],
    ]
    documents = [
        ["DOC-012", "Operations Memo", "P101 customer commitment", "2026-09-27", "P101", "Current", "Due soon."],
        ["DOC-013", "Policy", "Old transfer policy", "2025-11-01", "ALL", "Superseded", "Two days."],
    ]
    return {
        "Demand_Inventory": pd.DataFrame(demand, columns=[
            "Date", "Product_ID", "Warehouse_ID", "Customer_Orders", "Units_Sold", "Opening_Stock",
            "Units_Received", "Closing_Stock", "Unit_Price_INR", "Promotion_Flag", "Notes"]),
        "Supplier_Deliveries": pd.DataFrame(orders, columns=[
            "PO_ID", "Supplier_ID", "Product_ID", "Warehouse_ID", "Order_Date", "Promised_Date",
            "Actual_Delivery_Date", "Ordered_Units", "Delivered_Units", "Unit_Cost_INR", "Delivery_Status",
            "Supplier_Notice_Ref"]),
        "Operational_Documents": pd.DataFrame(documents, columns=[
            "Document_ID", "Document_Type", "Title", "Effective_Date", "Product_or_Supplier", "Status",
            "Document_Text"]),
    }


@pytest.fixture
def sheets():
    return make_sheets()


@pytest.fixture
def row(sheets):
    """Find a stock record by product, warehouse and date."""
    demand = sheets["Demand_Inventory"]

    def _row(product, warehouse, date):
        match = (demand.Product_ID == product) & (demand.Warehouse_ID == warehouse) & (demand.Date == date)
        return demand.index[match][0]
    return _row


def write_book(sheets, path):
    with pd.ExcelWriter(path) as writer:
        for sheet, frame in sheets.items():
            frame.to_excel(writer, sheet_name=sheet, index=False)
    return path


@pytest.fixture
def save(tmp_path):
    return lambda sheets, name="book.xlsx": write_book(sheets, tmp_path / name)


@pytest.fixture
def database(tmp_path):
    return tmp_path / "test.db"


@pytest.fixture(scope="session")
def finished_database(tmp_path_factory):
    """Results for the standard workbook. Calculated once; each test gets its own copy."""
    folder = tmp_path_factory.mktemp("standard")
    pipeline.run(write_book(make_sheets(), folder / "book.xlsx"), folder / "standard.db")
    return folder / "standard.db"


@pytest.fixture
def client(finished_database, database, monkeypatch):
    shutil.copyfile(finished_database, database)
    monkeypatch.setenv("DATABASE_PATH", str(database))
    return TestClient(app)
