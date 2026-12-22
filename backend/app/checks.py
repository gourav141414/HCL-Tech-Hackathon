"""Find problems in the data. Nothing here changes the data."""

from collections.abc import Iterator
from dataclasses import dataclass

import pandas as pd

from app import config, forecast
from app.ingest import Dataset

PAIR = ["Product_ID", "Warehouse_ID"]
RECEIPT_RUN_DAYS = 5  # receipts normally arrive about weekly, so 5 days in a row is unusual

# What each problem is, and what the app does about it. Shown to the planner in this order.
CATALOGUE = {
    "stock_not_reconciled": (
        "Supplier deliveries do not match stock receipts",
        "We trust the closing stock. Delivered purchase orders are never added to it.",
    ),
    "receipt_run": (
        "Unusual run of daily receipts",
        "Someone should count this stock before anyone relies on it.",
    ),
    "delivery_not_in_stock": (
        "Marked delivered today, but not in the stock record",
        "Not counted as stock. Check with the warehouse.",
    ),
    "stockout_sales": (
        "Sales were lower than orders because stock ran out",
        "We forecast from customer orders, not sales.",
    ),
    "missing_orders": (
        "Customer orders missing",
        "Kept as missing. Never treated as zero.",
    ),
    "missing_receipts": (
        "Units received missing",
        "Kept as missing. The amount implied by the stock change is shown, not filled in.",
    ),
    "stock_arithmetic": (
        "Closing stock does not add up",
        "Closing stock is used as recorded. Check with the warehouse.",
    ),
    "po_overdue": (
        "Open purchase orders past their promised date",
        "Not counted as incoming stock.",
    ),
    "po_unconfirmed": (
        "Unconfirmed purchase orders",
        "Not counted as incoming stock.",
    ),
    "document_superseded": (
        "Out-of-date documents",
        "Not used as evidence.",
    ),
}


def find_issues(data: Dataset) -> list[tuple[str, str, str]]:
    """Return (code, record, detail) for every problem found."""
    demand, orders = data.demand, data.orders
    today = demand.Date.max()
    issues: list[tuple[str, str, str]] = []

    for row in demand[demand.Customer_Orders.isna()].itertuples():
        issues.append(("missing_orders", _where(row), f"{row.Units_Sold:.0f} units were sold that day"))

    implied = demand.Closing_Stock - demand.Opening_Stock + demand.Units_Sold
    for row in demand.assign(implied=implied)[demand.Units_Received.isna()].itertuples():
        issues.append(("missing_receipts", _where(row), f"Stock change implies {row.implied:.0f} units"))

    wrong = demand.Units_Received.notna() & (implied != demand.Units_Received)
    for row in demand.assign(gap=implied - demand.Units_Received)[wrong].itertuples():
        issues.append(("stock_arithmetic", _where(row), f"Off by {row.gap:+.0f} units"))

    short = demand[demand.Units_Sold < demand.Customer_Orders]
    for (product, warehouse), rows in short.groupby(PAIR):
        lost = (rows.Customer_Orders - rows.Units_Sold).sum()
        issues.append(("stockout_sales", f"{product} {warehouse}", f"{lost:.0f} units not sold over {len(rows)} days"))

    issues += _stock_issues(demand, orders, today)

    waiting = orders[orders.Actual_Delivery_Date.isna()]
    overdue = waiting[(waiting.Delivery_Status == "Open") & (waiting.Promised_Date <= today)]
    unconfirmed = waiting[waiting.Delivery_Status == "Unconfirmed"]
    for code, rows in (("po_overdue", overdue), ("po_unconfirmed", unconfirmed)):
        for row in rows.sort_values("Promised_Date").itertuples():
            detail = f"{row.Ordered_Units:.0f} units from {row.Supplier_ID}, promised {_day(row.Promised_Date)}"
            issues.append((code, f"{row.PO_ID} {row.Product_ID} {row.Warehouse_ID}", detail))

    old = data.documents[data.documents.Status.str.lower() != "current"]
    for row in old.itertuples():
        issues.append(("document_superseded", row.Document_ID, row.Title))
    return issues


def compare_with_brief(data: Dataset) -> list[dict]:
    """The brief's figures for the key product, next to the same figures in the data."""
    product, supplier = config.BRIEF["product_id"], config.BRIEF["supplier_id"]
    orders = data.orders[data.orders.Product_ID == product]
    recent = orders[orders.Order_Date > data.demand.Date.max() - pd.Timedelta(days=30)]
    table = forecast.order_table(data.demand)
    if product not in table or recent.empty:
        return []
    fortnight, week = (forecast.rise(table, days)[product] - 1 for days in (14, 7))
    ever, lately = (rows.Ordered_Units[rows.Supplier_ID == supplier].sum() / rows.Ordered_Units.sum() for rows in (orders, recent))
    found = [
        (f"Orders rose {config.BRIEF['rise']:.0%}",
         f"{_nearest_5(fortnight)} over the last 14 days and {_nearest_5(week)} over the last 7, each against the four weeks before"),
        (f"The primary supplier provides {config.BRIEF['supplier_share']:.0%} of components",
         f"{supplier} has {ever:.0%} of all {product} units ordered, and {lately:.0%} of those ordered in the last 30 days"),
    ]
    return [{"product_id": product, "position": i, "brief": brief, "data": said} for i, (brief, said) in enumerate(found, 1)]


def _nearest_5(share: float) -> str:
    return f"{round(share * 20) * 5:+}%"


@dataclass(frozen=True)
class ReceiptRun:
    product: str
    warehouse: str
    start: pd.Timestamp
    end: pd.Timestamp
    days: int
    received: float
    supplied: float  # what suppliers say they delivered in the same days


def receipt_runs(demand: pd.DataFrame, orders: pd.DataFrame) -> Iterator[ReceiptRun]:
    """Stock received many days in a row, when deliveries normally come about weekly."""
    delivered = orders[orders.Actual_Delivery_Date.notna()]
    for (product, warehouse), rows in demand.sort_values("Date").groupby(PAIR):
        got = rows.Units_Received.fillna(0) > 0
        run_id = (got != got.shift()).cumsum()
        for _, run in rows[got].groupby(run_id[got]):
            if len(run) < RECEIPT_RUN_DAYS:
                continue
            start, end = run.Date.min(), run.Date.max()
            mine = delivered[(delivered.Product_ID == product) & (delivered.Warehouse_ID == warehouse)]
            supplied = mine[mine.Actual_Delivery_Date.between(start, end)].Delivered_Units.sum()
            yield ReceiptRun(product, warehouse, start, end, len(run), run.Units_Received.sum(), supplied)


def _stock_issues(demand: pd.DataFrame, orders: pd.DataFrame, today: pd.Timestamp) -> list[tuple[str, str, str]]:
    issues = []
    delivered = orders[orders.Actual_Delivery_Date.notna()]
    arrivals = delivered.groupby(["Actual_Delivery_Date", *PAIR]).Delivered_Units.sum()
    arrivals.index.names = ["Date", *PAIR]
    receipts = demand.set_index(["Date", *PAIR]).Units_Received
    both = pd.concat([arrivals.rename("delivered"), receipts.rename("received")], axis=1)
    both = both[both.delivered.notna()]
    if len(both):
        matching = int((both.delivered == both.received).sum())
        if matching < len(both):
            issues.append((
                "stock_not_reconciled", "All products",
                f"{matching} of {len(both)} delivery days match by quantity. "
                f"Suppliers delivered {delivered.Delivered_Units.sum():,.0f} units; "
                f"warehouses recorded {demand.Units_Received.sum():,.0f}",
            ))

    for run in receipt_runs(demand, orders):
        issues.append((
            "receipt_run", f"{run.product} {run.warehouse}",
            f"{run.received:.0f} units received over {run.days} days in a row, "
            f"{_day(run.start)} to {_day(run.end)}. Suppliers delivered {run.supplied:.0f} in that time",
        ))

    last_day = demand[demand.Date == today].set_index(PAIR).Units_Received.fillna(0)
    for row in delivered[delivered.Actual_Delivery_Date == today].itertuples():
        if last_day.get((row.Product_ID, row.Warehouse_ID), 0) == 0:
            issues.append((
                "delivery_not_in_stock", f"{row.PO_ID} {row.Product_ID} {row.Warehouse_ID}",
                f"{row.Delivered_Units:.0f} units from {row.Supplier_ID}",
            ))
    return issues


def _where(row) -> str:
    return f"{row.Product_ID} {row.Warehouse_ID}, {_day(row.Date)}"


def _day(date: pd.Timestamp) -> str:
    return f"{date.day} {date:%b}"
