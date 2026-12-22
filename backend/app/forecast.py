"""Demand forecast: recent orders, adjusted for the day of the week.

Everything here works on a table of customer orders with one row per day and one column per
(product, warehouse). A missing value means the record is missing, never zero.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

METHOD = "Recent orders and day of the week"

# How much each new day counts. Errors barely change between 0.1 and 0.3.
SMOOTHING = 0.2

# A product has "jumped" when its last 7 days are at least this far above the 28 days before.
JUMP_RATIO = 1.3
# Agreed with the team: growth repeats the 40% rise in the brief, and fading takes a week.
GROWTH = 1.4
FADE_DAYS = 7
CASES = {
    "Fades": f"Orders fall back to normal over {FADE_DAYS} days",
    "Holds": "Orders stay at last week's level",
    "Grows": f"Orders rise another {GROWTH - 1:.0%}",
}


def order_table(demand: pd.DataFrame) -> pd.DataFrame:
    return demand.pivot(index="Date", columns=["Product_ID", "Warehouse_ID"], values="Customer_Orders").sort_index()


def next_days(orders: pd.DataFrame, days: int) -> pd.DatetimeIndex:
    return pd.date_range(orders.index[-1] + pd.Timedelta(days=1), periods=days, name="Date")


def weekday_effect(orders: pd.DataFrame) -> pd.Series:
    """How busy each weekday is compared with an average day. 1.12 means 12% busier."""
    by_day = orders.groupby(orders.index.day_of_week).agg(["sum", "count"])
    sums = by_day.xs("sum", axis=1, level=-1).sum(axis=1)
    counts = by_day.xs("count", axis=1, level=-1).sum(axis=1)
    overall = sums.sum() / counts.sum()
    return (sums / counts / overall).reindex(range(7)).replace(0, np.nan).fillna(1.0)


def smoothed_level(orders: pd.DataFrame, effect: pd.Series) -> pd.Series:
    """A normal day's orders right now, with newer days counting more. Missing days are skipped."""
    normal = orders.div(effect.loc[orders.index.day_of_week].to_numpy(), axis=0)
    level = normal.head(7).mean().fillna(normal.mean()).to_numpy()
    if np.isnan(level).any():
        names = ", ".join(" ".join(pair) for pair in orders.columns[np.isnan(level)])
        raise ValueError(f"No customer orders recorded for {names}.")
    for day in normal.to_numpy():
        level = np.where(np.isnan(day), level, SMOOTHING * np.nan_to_num(day) + (1 - SMOOTHING) * level)
    return pd.Series(level, index=orders.columns)


def recent_level(orders: pd.DataFrame, effect: pd.Series, start: int, end: int | None = None) -> pd.Series:
    """Average normal day between two positions counted from the end, such as -7 to the end."""
    part = orders.iloc[start:end]
    return part.div(effect.loc[part.index.day_of_week].to_numpy(), axis=0).mean()


def rise(orders: pd.DataFrame, days: int) -> pd.Series:
    """Each product's average orders in the last days, divided by the 28 days before them."""
    daily = orders.T.groupby(level="Product_ID").mean().T
    return daily.iloc[-days:].mean() / daily.iloc[-days - 28:-days].mean()


def jumps(orders: pd.DataFrame) -> dict[str, float]:
    """Products whose orders have recently jumped, with last 7 days divided by the 28 days before."""
    if len(orders) < 35:
        return {}
    return {product: float(value) for product, value in rise(orders, 7).items() if value >= JUMP_RATIO}


def forecast_orders(orders: pd.DataFrame, days: int) -> pd.DataFrame:
    """Expected orders for the coming days. After a jump, assumes the last 7 days' level holds."""
    effect = weekday_effect(orders)
    level = smoothed_level(orders, effect)
    jumped = level.index.get_level_values("Product_ID").isin(jumps(orders))
    level = level.where(~jumped, recent_level(orders, effect, -7).fillna(level))
    return _spread(orders, effect, pd.DataFrame([level] * days), days)


def jump_cases(orders: pd.DataFrame, days: int) -> dict[str, pd.DataFrame]:
    """Three possible futures for products that have jumped. Empty if none has."""
    products = jumps(orders)
    if not products:
        return {}
    effect = weekday_effect(orders)
    mine = orders.loc[:, orders.columns.get_level_values("Product_ID").isin(products)]
    now = recent_level(mine, effect, -7)
    before = recent_level(mine, effect, -35, -7)
    fading = [now + (before - now) * min(1, (day + 1) / FADE_DAYS) for day in range(days)]
    levels = {"Fades": fading, "Holds": [now] * days, "Grows": [now * GROWTH] * days}
    return {name: _spread(mine, effect, pd.DataFrame(level), days) for name, level in levels.items()}


def _spread(orders: pd.DataFrame, effect: pd.Series, levels: pd.DataFrame, days: int) -> pd.DataFrame:
    """Turn normal-day levels into daily orders using the weekday effect."""
    dates = next_days(orders, days)
    table = levels.to_numpy() * effect.loc[dates.day_of_week].to_numpy()[:, None]
    return pd.DataFrame(table, index=dates, columns=orders.columns)


@dataclass(frozen=True)
class Ranges:
    """Multiply a forecast by these to get the likely range. Taken from past errors."""

    week: tuple[float, float]
    day: tuple[float, float]
