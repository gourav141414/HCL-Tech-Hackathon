import numpy as np
import pandas as pd
import pytest

from app import backtest
from app.forecast import forecast_orders, jump_cases, jumps, weekday_effect

PAIRS = pd.MultiIndex.from_tuples(
    [("P101", "WH-WEST"), ("P108", "WH-WEST")], names=["Product_ID", "Warehouse_ID"])


def flat(days=91, units=10.0):
    """The same orders every day, ending Monday 28 Sep 2026."""
    dates = pd.date_range(end="2026-09-28", periods=days, name="Date")
    return pd.DataFrame(units, index=dates, columns=PAIRS)


def test_steady_orders_give_a_steady_forecast():
    forecast = forecast_orders(flat(), 14)
    assert np.allclose(forecast, 10)
    assert (str(forecast.index[0].date()), len(forecast)) == ("2026-09-29", 14)


def test_missing_days_are_skipped_not_counted_as_zero():
    orders = flat()
    orders.iloc[-3:, 0] = np.nan
    orders.iloc[0, 1] = np.nan
    assert np.allclose(forecast_orders(orders, 7), 10)


def test_busy_weekdays_are_learned():
    orders = flat()
    orders[orders.index.day_of_week == 4] = 24.0  # Fridays; the average day is then 12
    assert weekday_effect(orders)[4] == pytest.approx(2)
    forecast = forecast_orders(orders, 7)
    assert np.allclose(forecast[forecast.index.day_of_week == 4], 24)
    assert np.allclose(forecast[forecast.index.day_of_week != 4], 10)


def test_a_product_with_no_orders_at_all_is_an_error():
    orders = flat()
    orders.iloc[:, 0] = np.nan
    with pytest.raises(ValueError, match="P101 WH-WEST"):
        forecast_orders(orders, 7)


def test_jump_is_found_and_each_case_follows_its_rule():
    orders = flat()
    orders.iloc[-7:, 0] = 17.0
    assert jumps(orders) == {"P101": pytest.approx(1.7)}
    cases = jump_cases(orders, 14)
    west = {name: table["P101", "WH-WEST"] for name, table in cases.items()}
    assert all(list(table.columns) == [("P101", "WH-WEST")] for table in cases.values())
    assert np.allclose(west["Holds"], 17)
    assert np.allclose(west["Grows"], 17 * 1.4)
    assert np.allclose(west["Fades"], [16, 15, 14, 13, 12, 11, 10] + [10] * 7)
    # the main forecast assumes the new level holds, and leaves other products alone
    assert np.allclose(forecast_orders(orders, 14), [[17, 10]] * 14)


def test_small_rises_are_not_a_jump():
    orders = flat()
    orders.iloc[-7:, 0] = 12.9
    assert jumps(orders) == {}
    assert jump_cases(orders, 14) == {}


def test_each_week_is_predicted_from_earlier_days_only(monkeypatch):
    orders = flat()
    seen = []

    def spy(past, days):
        seen.append((past.index[-1], len(past)))
        return forecast_orders(past, days)

    monkeypatch.setattr(backtest, "METHODS", {backtest.METHOD: spy})
    errors, _, _ = backtest.run(orders)
    assert [str(day.date()) for day, _ in seen] == [
        "2026-08-17", "2026-08-24", "2026-08-31", "2026-09-07", "2026-09-14", "2026-09-21"]
    assert sorted(errors.week.unique()) == [day + pd.Timedelta(days=1) for day, _ in seen]


@pytest.mark.parametrize("name", backtest.METHODS)
def test_no_method_sees_the_week_it_predicts(name, monkeypatch):
    """Changing the final week changes what we score against, but not what was predicted."""
    monkeypatch.setattr(backtest, "METHODS", {backtest.METHOD: backtest.METHODS[name]})
    orders = flat()
    orders += np.random.default_rng(1).integers(0, 5, orders.shape)
    changed = orders.copy()
    changed.iloc[-7:] = 99.0
    before, after = (backtest.run(table)[0] for table in (orders, changed))
    assert before.actual.sum() < after.actual.sum()
    assert np.allclose(before.actual + before.error, after.actual + after.error)  # what was predicted


@pytest.mark.parametrize("name", backtest.METHODS)
def test_a_product_nobody_orders_does_not_break_a_method(name):
    orders = flat()
    orders.iloc[:, 0] = 0.0
    forecast = backtest.METHODS[name](orders, 7)
    assert np.allclose(forecast["P101"], 0, atol=0.1) and np.allclose(forecast["P108"], 10, rtol=0.1)


def test_errors_match_a_hand_calculation():
    orders = flat()
    orders.iloc[-7:, 0] = 20.0  # last week doubles for P101 after a steady 10
    orders.iloc[-1, 0] = np.nan  # not scored
    errors, checks, ranges = backtest.run(orders)
    last = errors[(errors.method == "Same day last week") & (errors.week == "2026-09-22")].set_index("Product_ID")
    assert last.loc["P101", ["abs_error", "error", "actual"]].tolist() == [60, -60, 120]
    assert last.loc["P108", ["abs_error", "error", "actual"]].tolist() == [0, 0, 70]
    # the doubled week cannot fall in a range learned from the steady weeks
    missed = checks[(checks.week == "2026-09-22") & (checks.Product_ID == "P101")]
    assert missed[["inside", "checked"]].values.tolist() == [[0, 1]]
    assert ranges.week[0] <= 1 <= ranges.week[1]


def test_too_little_history_is_an_error():
    with pytest.raises(ValueError, match="needs 84 days"):
        backtest.run(flat(days=83))
