import pandas as pd
import pytest

from app import supply
from app.ingest import read_workbook

TODAY = pd.Timestamp("2026-09-28")
NOTICE = ["DOC-004", "Supplier Notice", "Line stopped", "2026-09-25", "P101 / S201", "Current", "8 to 12 days."]


def po(number, supplier, product, promised, status="Open", actual=None, ordered=100, delivered=None):
    return [number, supplier, product, "WH-WEST", "2026-07-01", promised, actual, ordered, delivered, 430, status, None]


@pytest.fixture
def undelivered(sheets, save):
    """S204 has delivered twice: 1 and 2 days late, 90% and 100% of the units."""
    def _run(*orders, notice=None):
        history = [po("H1", "S204", "P108", "2026-08-01", "Delivered late", "2026-08-02", 100, 90),
                   po("H2", "S204", "P108", "2026-08-10", "Delivered late", "2026-08-12", 100, 100)]
        columns = sheets["Supplier_Deliveries"].columns
        sheets["Supplier_Deliveries"] = pd.DataFrame([*history, *orders], columns=columns)
        if notice:
            docs = sheets["Operational_Documents"]
            docs.loc[len(docs)] = notice
        found = supply.undelivered_orders(read_workbook(save(sheets)), TODAY)
        return found.set_index("po_id")
    return _run


def test_open_order_uses_the_suppliers_record(undelivered):
    found = undelivered(po("A", "S204", "P108", "2026-10-01")).loc["A"]
    assert found.expected_by == pd.Timestamp("2026-10-03")  # average of 1 and 2 days late, rounded up
    assert found.expected_units == pytest.approx(95)


def test_new_supplier_uses_the_average_of_all(undelivered):
    assert undelivered(po("A", "S299", "P108", "2026-10-01")).loc["A"].expected_units == pytest.approx(95)


@pytest.mark.parametrize("order, reason", [
    (po("A", "S204", "P108", "2026-10-01", "Unconfirmed"), "not confirmed"),
    (po("A", "S204", "P108", "2026-09-27"), "has passed"),
    (po("A", "S204", "P108", "2026-09-28"), "has passed"),  # today is over, and it did not come
])
def test_orders_we_do_not_count(undelivered, order, reason):
    found = undelivered(order)
    assert pd.isna(found.loc["A"].expected_by) and reason in found.loc["A"].note
    assert supply.order_arrivals(found.reset_index(), TODAY) == {}


def test_reported_delay_uses_the_longest_day(undelivered):
    found = undelivered(po("A", "S201", "P101", "2026-09-21"), notice=NOTICE)
    assert [f"{found.loc['A'][c]:%d %b}" for c in ("expected_from", "expected_by")] == ["29 Sep", "03 Oct"]
    assert found.loc["A"].source == "DOC-004"
    assert supply.order_arrivals(found.reset_index(), TODAY) == {("P101", "WH-WEST"): {5: pytest.approx(95)}}


def test_reported_delay_needs_a_current_document(undelivered):
    old = [*NOTICE[:5], "Superseded", NOTICE[6]]
    assert "has passed" in undelivered(po("A", "S201", "P101", "2026-09-21"), notice=old).loc["A"].note


def receipts(days_ago_and_units, days=60):
    table = pd.DataFrame({("P1", "W"): [0.0] * days}, index=pd.date_range(end=TODAY, periods=days))
    for ago, units in days_ago_and_units:
        table.iloc[-1 - ago, 0] = units
    return table


def test_weekly_delivery_repeats_on_its_day_at_the_average_size():
    steady = receipts([(33, 999), (26, 100), (19, 120), (12, 80), (5, 100)])
    assert supply.weekly_arrivals(steady, 14) == {("P1", "W"): {2: 100, 9: 100}}
    missed = receipts([(40, 100), (33, 100), (26, 100), (19, 100), (12, 100)])  # last week's never came
    assert supply.weekly_arrivals(missed, 14) == {("P1", "W"): {2: 100, 9: 100}}


def test_no_weekly_habit_means_no_assumed_delivery():
    assert supply.weekly_arrivals(receipts([]), 14) == {}
    assert supply.weekly_arrivals(receipts([(12, 100), (5, 100)]), 14) == {}
    assert supply.weekly_arrivals(receipts([(50, 9), (41, 9), (30, 9), (17, 9), (3, 9)]), 14) == {}


def test_weekly_check_counts_misses():
    on_time = receipts([(ago, 100) for ago in range(5, 60, 7)])
    assert supply.check_weekly(on_time, 3) == {"weekly_right": 3, "weekly_checked": 3, "weekly_size_error": 0}
    on_time.iloc[-6, 0] = 0  # the latest one did not come
    assert supply.check_weekly(on_time, 3) == {"weekly_right": 2, "weekly_checked": 3, "weekly_size_error": 0.5}
