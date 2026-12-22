"""Hand-calculated examples. Orders are 10 a day unless stated."""

import pytest

from app.risk import assess, runway

TEN = [10] * 14


@pytest.mark.parametrize("stock, short, days, full_days, level", [
    (0, 70, 0, 0, "Critical"),
    (19, 51, 1.9, 1, "Critical"),
    (20, 50, 2, 2, "High"),
    (69, 1, 6.9, 6, "High"),
    (70, 0, 7, 7, "Watch"),       # exactly covers the week, so nothing is short
    (139, 0, 13.9, 13, "Watch"),
    (140, 0, None, None, "OK"),   # outlasts the 14-day forecast
])
def test_levels_and_boundaries(stock, short, days, full_days, level):
    risk = assess(stock, TEN, 7)
    assert risk.expected_orders == 70
    assert risk.short_units == short
    assert risk.days_of_stock == (None if days is None else pytest.approx(days))
    assert risk.full_days == full_days
    assert risk.level == level


def test_busy_days_use_stock_faster():
    # 5 on day one leaves 10, which is half of day two's 20
    assert assess(15, [5, 20, 5, 5, 5, 5, 5], 7).days_of_stock == pytest.approx(1.5)


def test_no_orders_means_no_risk():
    risk = assess(0, [0] * 14, 7)
    assert (risk.short_units, risk.level) == (0, "OK")


def test_rejects_impossible_input():
    with pytest.raises(ValueError):
        assess(-1, TEN, 7)
    with pytest.raises(ValueError):
        assess(10, [10] * 3, 7)


@pytest.mark.parametrize("stock, arrivals, short, days, level", [
    (0, {3: 25}, 45, 0, "Critical"),       # days 1-2 unmet (20), then 25 covers 2.5 days, then 25 more unmet
    (20, {3: 100}, 0, 12, "Watch"),        # arrives just in time
    (10, {4: 1000}, 20, 1, "Critical"),    # plenty, but too late for days 2 and 3
    (0, {1: 140}, 0, None, "OK"),          # arrives tomorrow morning
    (30, {8: 500}, 40, 3, "High"),         # after the week, so it does not help the week
])
def test_deliveries_day_by_day(stock, arrivals, short, days, level):
    risk = assess(stock, TEN, 7, arrivals)
    assert (risk.short_units, risk.days_of_stock, risk.level) == (short, days, level)


def test_runway_separates_sure_from_maybe():
    low, high = [8] * 14, [16] * 14
    assert runway(40, low, high) == ((0, 2.5), [(2.5, 5)])
    # 24 more on day 8 covers three quiet days after a gap
    assert runway(40, low, high, {8: 24}) == ((0, 2.5), [(2.5, 5), (7, 10)])
    assert runway(0, low, high) == (None, [])
    assert runway(500, low, high) == ((0, 14), [])


def test_more_supply_never_makes_things_worse():
    for stock in range(0, 160, 7):
        for day in range(1, 15):
            before, after = assess(stock, TEN, 7), assess(stock, TEN, 7, {day: 35})
            assert after.short_units <= before.short_units
            assert (after.days_of_stock or 14) >= (before.days_of_stock or 0)
