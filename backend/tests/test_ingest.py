import sqlite3

import pytest

from app import pipeline
from app.checks import find_issues
from app.ingest import IngestError, read_workbook


def codes(data):
    return [code for code, _, _ in find_issues(data)]


def test_missing_orders_stay_missing(sheets, row, save, database):
    sheets["Demand_Inventory"].loc[row("P101", "WH-WEST", "2026-09-20"), "Customer_Orders"] = None
    path = save(sheets)
    pipeline.run(path, database)
    with sqlite3.connect(database) as conn:
        assert conn.execute("SELECT COUNT(*) FROM demand_inventory WHERE customer_orders IS NULL").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM demand_inventory WHERE customer_orders = 0").fetchone()[0] == 0
    assert "missing_orders" in codes(read_workbook(path))


def test_missing_receipt_shows_implied_amount(sheets, row, save):
    demand = sheets["Demand_Inventory"]
    today = row("P101", "WH-NORTH", "2026-09-28")
    demand.loc[today, "Units_Received"] = None
    demand.loc[today, "Opening_Stock"] -= 40
    issues = find_issues(read_workbook(save(sheets)))
    assert ("missing_receipts", "P101 WH-NORTH, 28 Sep", "Stock change implies 40 units") in issues


def test_finds_each_kind_of_problem(sheets, row, save):
    demand = sheets["Demand_Inventory"]
    demand.loc[row("P108", "WH-NORTH", "2026-09-10"), "Units_Sold"] = 4       # sold less than ordered, and stock no longer adds up
    run = (demand.Product_ID == "P101") & demand.Date.between("2026-09-01", "2026-09-06")
    demand.loc[run, "Units_Received"] = 7  # six days in a row
    found = set(codes(read_workbook(save(sheets))))
    assert {"stockout_sales", "stock_arithmetic", "receipt_run", "stock_not_reconciled",
            "po_overdue", "po_unconfirmed", "document_superseded"} <= found


def test_delivery_today_without_receipt_is_flagged(sheets, row, save):
    issues = find_issues(read_workbook(save(sheets)))
    assert ("delivery_not_in_stock", "PO3 P101 WH-WEST", "30 units from S201") in issues
    sheets["Demand_Inventory"].loc[row("P101", "WH-WEST", "2026-09-28"), "Units_Received"] = None
    assert "delivery_not_in_stock" in codes(read_workbook(save(sheets)))


def test_loading_twice_adds_nothing(sheets, save, database):
    path = save(sheets)
    assert pipeline.run(path, database) == pipeline.run(path, database)


def test_failed_load_keeps_old_results(sheets, save, database):
    first = pipeline.run(save(sheets), database)
    sheets["Demand_Inventory"].loc[0, "Closing_Stock"] = -5
    with pytest.raises(IngestError):
        pipeline.run(save(sheets, "bad.xlsx"), database)
    with sqlite3.connect(database) as conn:
        assert conn.execute("SELECT COUNT(*) FROM risk_results").fetchone()[0] == first["risk_results"]


def drop_sheet(s): del s["Supplier_Deliveries"]
def drop_column(s): s["Demand_Inventory"] = s["Demand_Inventory"].drop(columns="Closing_Stock")
def bad_date(s): s["Demand_Inventory"].loc[2, "Date"] = "31/31/2026"
def bad_number(s): s["Supplier_Deliveries"]["Ordered_Units"] = ["50", "many", "30"]
def negative(s): s["Demand_Inventory"].loc[2, "Units_Sold"] = -1
def duplicate(s): s["Demand_Inventory"].loc[1] = s["Demand_Inventory"].loc[0]
def blank_id(s): s["Supplier_Deliveries"].loc[0, "Product_ID"] = None
def no_rows(s): s["Operational_Documents"] = s["Operational_Documents"].head(0)


@pytest.mark.parametrize("damage, message", [
    (drop_sheet, "Missing sheet: Supplier_Deliveries"),
    (drop_column, "missing column Closing_Stock"),
    (bad_date, "Date is not a valid YYYY-MM-DD date in row 4"),
    (bad_number, "Ordered_Units is not a number in row 3"),
    (negative, "Units_Sold is negative in row 4"),
    (duplicate, "appears more than once in row 2, 3"),
    (blank_id, "Product_ID is blank in row 2"),
    (no_rows, "Operational_Documents: no rows"),
])
def test_bad_workbooks_are_rejected_with_a_clear_reason(sheets, save, damage, message):
    damage(sheets)
    with pytest.raises(IngestError, match=message.replace("+", r"\+")):
        read_workbook(save(sheets))


def test_missing_or_damaged_file(tmp_path):
    with pytest.raises(IngestError, match="not found"):
        read_workbook(tmp_path / "nothing.xlsx")
    (tmp_path / "broken.xlsx").write_text("not a workbook")
    with pytest.raises(IngestError, match="could not be opened"):
        read_workbook(tmp_path / "broken.xlsx")
