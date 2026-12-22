"""Test forecasts on past weeks. Each week is predicted using only the days before it."""

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import PoissonRegressor

from app.forecast import METHOD, Ranges, forecast_orders, next_days

WEEKS = 6
DAYS = 7
MIN_TRAINING_DAYS = 42
RANGE = (0.1, 0.9)  # the middle 80% of past results


def seven_day_average(orders: pd.DataFrame, days: int) -> pd.DataFrame:
    return pd.DataFrame([orders.tail(7).mean()] * days, index=next_days(orders, days))


def same_day_last_week(orders: pd.DataFrame, days: int) -> pd.DataFrame:
    last = orders.ffill().tail(7).to_numpy()
    return pd.DataFrame([last[d % 7] for d in range(days)], index=next_days(orders, days), columns=orders.columns)


def poisson_regression(orders: pd.DataFrame, days: int) -> pd.DataFrame:
    return _learned(orders, days, PoissonRegressor(alpha=1e-3, max_iter=300))


def gradient_boosting(orders: pd.DataFrame, days: int) -> pd.DataFrame:
    model = HistGradientBoostingRegressor(
        loss="poisson", max_iter=120, max_depth=3, learning_rate=0.05, early_stopping=False, random_state=0)
    return _learned(orders, days, model)


METHODS = {
    METHOD: forecast_orders,
    "Poisson regression (ML)": poisson_regression,
    "Gradient boosting (ML)": gradient_boosting,
    "Average of the last 7 days": seven_day_average,
    "Same day last week": same_day_last_week,
}


def _learned(orders: pd.DataFrame, days: int, model) -> pd.DataFrame:
    """Train on every past day that has 28 days before it and a full forecast period after it.

    The model learns orders as a share of each warehouse's own 28-day average, not raw units, so
    busy and quiet warehouses teach it the same patterns. Busy ones count more.
    """
    values, weekdays = orders.to_numpy(), orders.index.day_of_week.to_numpy()
    x, y, weight = [], [], []
    for start in range(28, len(orders) - days + 1):
        for ahead in range(days):
            target = values[start + ahead]
            known = ~np.isnan(target)
            usual, features = _features(values[:start], ahead, weekdays[start + ahead])
            x.append(features[known])
            y.append((target / usual)[known])
            weight.append(usual[known])
    model.fit(np.vstack(x), np.concatenate(y), sample_weight=np.concatenate(weight))
    dates = next_days(orders, days)
    rows = []
    for ahead, date in enumerate(dates):
        usual, features = _features(values, ahead, date.weekday())
        rows.append(usual * model.predict(features))
    return pd.DataFrame(rows, index=dates, columns=orders.columns)


def _features(past: np.ndarray, ahead: int, weekday: int) -> tuple[np.ndarray, np.ndarray]:
    """The 28-day average, and what the model sees: recent orders compared with it, and the weekday."""
    usual = np.maximum(np.nanmean(past[-28:], axis=0), 0.1)  # never zero, because we divide by it
    same_day = past[-7 + ahead % 7]
    recent = [*(np.nanmean(past[-days:], axis=0) for days in (3, 7, 14)), np.where(np.isnan(same_day), usual, same_day)]
    compared = [np.log(np.maximum(level / usual, 0.05)) for level in recent]
    flags = [np.full(len(usual), weekday == day) for day in range(7)]
    return usual, np.column_stack([*compared, np.full(len(usual), ahead), *flags])


def run(orders: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, Ranges]:
    """Return errors by method, week and product; range checks by week and product; and the ranges."""
    needed = MIN_TRAINING_DAYS + WEEKS * DAYS
    if len(orders) < needed:
        raise ValueError(f"The forecast needs {needed} days of orders to test itself, but the data has {len(orders)}.")

    errors, week_ratios, day_ratios = [], {}, {}
    for back in range(WEEKS, 0, -1):
        cut = len(orders) - back * DAYS
        past, actual = orders.iloc[:cut], orders.iloc[cut:cut + DAYS]
        week = actual.index[0]
        for name, method in METHODS.items():
            guess = method(past, DAYS).where(actual.notna())
            by_product = pd.DataFrame({
                "abs_error": (guess - actual).abs().sum(), "error": (guess - actual).sum(), "actual": actual.sum(),
            }).groupby(level="Product_ID").sum()
            errors.append(by_product.assign(method=name, week=week).reset_index())
            if name == METHOD:
                week_ratios[week] = actual.sum() / guess.sum()
                day_ratios[week] = (actual / guess).stack(["Product_ID", "Warehouse_ID"])

    week_ratios, day_ratios = pd.DataFrame(week_ratios), pd.concat(day_ratios)
    ranges = Ranges(week=_limits(week_ratios.to_numpy()), day=_limits(day_ratios.to_numpy()))
    return pd.concat(errors, ignore_index=True), _check_ranges(week_ratios), ranges


def _limits(ratios: np.ndarray) -> tuple[float, float]:
    low, high = np.nanquantile(ratios, RANGE)
    return float(low), float(high)


def _check_ranges(ratios: pd.DataFrame) -> pd.DataFrame:
    """How often did real orders land in the range? Each week is checked against the other weeks only."""
    checks = []
    for week in ratios.columns:
        low, high = _limits(ratios.drop(columns=week).to_numpy())
        inside = ratios[week].between(low, high)
        by_product = inside.groupby(level="Product_ID").agg(["sum", "count"])
        checks.append(by_product.set_axis(["inside", "checked"], axis=1).assign(week=week).reset_index())
    return pd.concat(checks, ignore_index=True)
