"""Compare stock and deliveries with expected orders, day by day."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.config import RISK_LEVELS

TINY = 1e-9  # ignore rounding in decimal sums
Period = tuple[float, float]  # start and end, in days from now


@dataclass(frozen=True)
class Risk:
    expected_orders: float
    short_units: float
    days_of_stock: float | None  # until the first unmet order; None means longer than the forecast
    full_days: int | None  # whole days covered; None means longer than the forecast
    level: str


def assess(
    stock: float, daily_orders: Sequence[float], shortage_days: int, arrivals: Mapping[int, float] | None = None
) -> Risk:
    """Arrivals map days from now (1 is tomorrow) to units, usable from the start of that day.

    Unmet orders are lost, not carried over, so a late delivery cannot hide an earlier shortage.
    """
    if shortage_days > len(daily_orders):
        raise ValueError("The forecast must cover the shortage period.")
    unmet, covered = _walk(stock, daily_orders, arrivals or {})
    days = _first_gap(covered, len(daily_orders))
    return Risk(
        expected_orders=float(sum(daily_orders[:shortage_days])),
        short_units=float(sum(unmet[:shortage_days])),
        days_of_stock=days,
        full_days=None if days is None else int(days + TINY),
        level=_level(days),
    )


def runway(
    stock: float, low: Sequence[float], high: Sequence[float], arrivals: Mapping[int, float] | None = None
) -> tuple[Period | None, list[Period]]:
    """The bars on the stock runway: what today's stock surely covers, and what may be covered.

    Sure means covered by stock on hand even if orders are high. Everything else needs lower
    orders or a delivery that has not arrived yet.
    """
    _, sure = _walk(stock, high, {})
    _, maybe = _walk(stock, low, arrivals or {})
    end = sure[0][1] if sure and sure[0][0] == 0 else 0.0
    rest = [(max(start, end), stop) for start, stop in maybe if stop > end + TINY]
    return ((0.0, end) if end else None), rest


def _walk(stock: float, daily_orders: Sequence[float], arrivals: Mapping[int, float]) -> tuple[list[float], list[Period]]:
    """Unmet orders for each day, and the periods in which every order is met."""
    if stock < 0 or any(units < 0 for units in arrivals.values()):
        raise ValueError("Stock cannot be negative.")
    left, unmet, covered = float(stock), [], []
    for day, orders in enumerate(daily_orders):
        left += arrivals.get(day + 1, 0.0)
        met = 1.0 if orders <= left + TINY else left / orders
        unmet.append(0.0 if met == 1.0 else orders - left)
        left = max(0.0, left - orders)
        if met == 0:
            continue
        if covered and covered[-1][1] == day:
            covered[-1] = (covered[-1][0], day + met)
        else:
            covered.append((float(day), day + met))
    return unmet, covered


def _first_gap(covered: list[Period], days: int) -> float | None:
    if not covered or covered[0][0] > 0:
        return 0.0
    return None if covered[0][1] >= days else covered[0][1]


def _level(days: float | None) -> str:
    if days is not None:
        for name, limit in RISK_LEVELS:
            if days < limit:
                return name
    return "OK"
