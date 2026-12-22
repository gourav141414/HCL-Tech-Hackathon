"""What could arrive in the coming days, and when.

There are three supply cases. They are alternatives and are never added together, because
supplier orders and stock receipts do not match in the data and may be the same goods.
"""

import math

import pandas as pd

from app.config import SUPPLIER_DELAYS
from app.ingest import Dataset

PAIR = ["Product_ID", "Warehouse_ID"]
CASES = {
    "none": ("Nothing arrives", "Counts only the stock we have today."),
    "orders": (
        "Open orders arrive",
        "Adds open supplier orders that have a likely date, a little late and a little short, as is usual.",
    ),
    "weekly": (
        "Weekly deliveries continue",
        "Adds the usual weekly delivery to each warehouse, at the average size of the last four.",
    ),
}
WEEK = 7
AVERAGE_OF = 4  # deliveries used for the usual size

Arrivals = dict[tuple[str, str], dict[int, float]]  # days from today (1 is tomorrow) -> units


def undelivered_orders(data: Dataset, today: pd.Timestamp) -> pd.DataFrame:
    """Supplier orders not yet received. Those we count have an expected_by date; the rest say why not."""
    usual = _supplier_habits(data.orders)
    current = set(data.documents.loc[data.documents.Status == "Current", "Document_ID"])
    rows = []
    for po in data.orders[data.orders.Actual_Delivery_Date.isna()].sort_values("Promised_Date").itertuples():
        late, share = usual.get(po.Supplier_ID, usual["all"])
        notice = SUPPLIER_DELAYS.get((po.Supplier_ID, po.Product_ID))
        first = last = source = None
        if po.Delivery_Status != "Open":
            note = "Not counted: the supplier has not confirmed it"
        elif notice and notice["source"] in current:
            source = notice["source"]
            first, last = (po.Promised_Date + pd.Timedelta(days=d) for d in notice["days"])
            note = f"Supplier reports a delay of {notice['days'][0]} to {notice['days'][1]} days, not final"
        else:
            first = last = po.Promised_Date + pd.Timedelta(days=late)
            note = f"Allows {late} days, this supplier's average delay rounded up"
        if last is not None and (last <= today or (source is None and po.Promised_Date <= today)):
            first = last = None
            note = "Not counted: the promised date has passed and there is no new date"
        rows.append({
            "po_id": po.PO_ID, "supplier_id": po.Supplier_ID, "product_id": po.Product_ID,
            "warehouse_id": po.Warehouse_ID, "promised_date": po.Promised_Date, "ordered_units": po.Ordered_Units,
            "status": po.Delivery_Status, "expected_from": first, "expected_by": last,
            "expected_units": None if last is None else po.Ordered_Units * share, "note": note, "source": source,
        })
    return pd.DataFrame(rows, columns=[
        "po_id", "supplier_id", "product_id", "warehouse_id", "promised_date", "ordered_units", "status",
        "expected_from", "expected_by", "expected_units", "note", "source"])


def _supplier_habits(orders: pd.DataFrame) -> dict[str, tuple[int, float]]:
    """For each supplier: average days late, rounded up, and the average share of an order delivered."""
    done = orders[orders.Actual_Delivery_Date.notna() & orders.Delivered_Units.notna()]
    late = (done.Actual_Delivery_Date - done.Promised_Date).dt.days
    share = done.Delivered_Units / done.Ordered_Units

    def habit(rows) -> tuple[int, float]:
        return max(0, math.ceil(late[rows].mean())), min(1.0, float(share[rows].mean()))

    habits = {supplier: habit(rows) for supplier, rows in done.groupby("Supplier_ID").groups.items()}
    return habits | {"all": habit(done.index) if len(done) else (0, 1.0)}


def order_arrivals(orders: pd.DataFrame, today: pd.Timestamp) -> Arrivals:
    """Uses the latest expected date, so a supplier's delay is never understated."""
    arrivals: Arrivals = {}
    for po in orders[orders.expected_by.notna()].itertuples():
        days = arrivals.setdefault((po.product_id, po.warehouse_id), {})
        ahead = (po.expected_by - today).days
        days[ahead] = days.get(ahead, 0.0) + po.expected_units
    return arrivals


def receipt_table(demand: pd.DataFrame) -> pd.DataFrame:
    return demand.pivot(index="Date", columns=PAIR, values="Units_Received").sort_index()


def weekly_arrivals(received: pd.DataFrame, days: int) -> Arrivals:
    """The usual weekly delivery, repeated. Skips a warehouse that has no weekly habit."""
    arrivals: Arrivals = {}
    today = received.index[-1]
    for pair in received.columns:
        past = received[pair]
        past = past[past > 0]
        if len(past) <= AVERAGE_OF or past.index.to_series().diff().dt.days.median() != WEEK:
            continue
        size = float(past.iloc[-AVERAGE_OF:].mean())
        since = (today - past.index[-1]).days
        first = WEEK - since % WEEK
        arrivals[pair] = {ahead: size for ahead in range(first, days + 1, WEEK)}
    return arrivals


def check_weekly(received: pd.DataFrame, weeks: int) -> dict[str, float]:
    """Predict each past week's deliveries from the days before it, then compare."""
    right = checked = 0
    missed = total = 0.0
    for back in range(weeks, 0, -1):
        end = len(received) - WEEK * back
        predicted = weekly_arrivals(received.iloc[:end], WEEK)
        actual = received.iloc[end:end + WEEK]
        for pair in received.columns:
            came = {ahead + 1: units for ahead, units in enumerate(actual[pair]) if units > 0}
            guess = predicted.get(pair, {})
            right += came.keys() == guess.keys()
            checked += 1
            missed += abs(sum(guess.values()) - sum(came.values()))
            total += sum(came.values())
    return {"weekly_right": right, "weekly_checked": checked, "weekly_size_error": missed / total if total else 0.0}
