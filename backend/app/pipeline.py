"""Load the workbook and calculate results. Run with: python -m app.pipeline"""

import hashlib
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from app import backtest, config, db, forecast, options, supply
from app.checks import compare_with_brief, find_issues
from app.ingest import Dataset, IngestError, read_workbook
from app.risk import assess, runway

PAIR = ["Product_ID", "Warehouse_ID"]


def run(dataset: Path, database: Path) -> dict[str, int]:
    """Replace everything in the database in one step. If anything fails, the old data stays."""
    rules = config.planning_rules()
    data = read_workbook(dataset)
    today = data.demand.Date.max()
    orders = forecast.order_table(data.demand)
    errors, range_checks, ranges = backtest.run(orders)
    expected = forecast.forecast_orders(orders, config.FORECAST_DAYS)
    cases = forecast.jump_cases(orders, config.FORECAST_DAYS)
    undelivered = supply.undelivered_orders(data, today)
    received = supply.receipt_table(data.demand)
    arrivals = {
        "none": {},
        "orders": supply.order_arrivals(undelivered, today),
        "weekly": supply.weekly_arrivals(received, config.FORECAST_DAYS),
    }

    low, high = _likely_range(expected, cases, ranges)
    risks = _risk_rows(data, expected, cases, ranges, today)
    short = risks["risk_results"].set_index(["product_id", "warehouse_id"]).short_units

    tables = {
        "demand_inventory": data.demand,
        "purchase_orders": data.orders,
        "documents": data.documents,
        "data_issues": pd.DataFrame(find_issues(data), columns=["code", "record", "detail"]),
        "brief_checks": pd.DataFrame(compare_with_brief(data)),
        "forecasts": _forecast_rows(expected, cases, ranges),
        "jumps": pd.DataFrame(forecast.jumps(orders).items(), columns=["product_id", "ratio"]),
        "forecast_cases": _case_rows(cases),
        "backtest_errors": errors,
        "range_checks": range_checks,
        "analysis_run": pd.DataFrame([{
            "id": 1, "as_of": today, "method": forecast.METHOD,
            **supply.check_weekly(received, backtest.WEEKS),
            "dataset_sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(),
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }]),
        "settings": pd.DataFrame(rules.items(), columns=["name", "value"]),
        **risks,
        "undelivered_orders": undelivered,
        **_supply_rows(data, expected, low, high, arrivals, today),
        **options.build(options.Situation(data, today, high, short, undelivered, rules)),
    }
    with db.rebuild(database) as conn:
        for name, frame in tables.items():
            _insert(conn, name, frame)
        return {name: conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in db.TABLES}


def _forecast_rows(expected: pd.DataFrame, cases: dict, ranges: forecast.Ranges) -> pd.DataFrame:
    low, high = expected * ranges.day[0], expected * ranges.day[1]
    if cases:  # after a jump, past errors say little, so the cases are the range
        low[cases["Fades"].columns], high[cases["Grows"].columns] = cases["Fades"], cases["Grows"]
    parts = {"units": expected, "low": low, "high": high}
    return pd.concat({k: v.stack(PAIR) for k, v in parts.items()}, axis=1).reset_index()


def _case_rows(cases: dict[str, pd.DataFrame]) -> pd.DataFrame:
    if not cases:
        return pd.DataFrame(columns=["name", "Date", *PAIR, "units"])
    return pd.concat({name: table.stack(PAIR) for name, table in cases.items()}, names=["name"]).rename("units").reset_index()


def _risk_rows(data: Dataset, expected: pd.DataFrame, cases: dict, ranges: forecast.Ranges, today: pd.Timestamp) -> dict:
    risks, results = [], []
    for row in data.demand[data.demand.Date == today].itertuples():
        pair = (row.Product_ID, row.Warehouse_ID)
        stock = int(row.Closing_Stock)
        risk = assess(stock, expected[pair].tolist(), config.SHORTAGE_DAYS)
        low, high = (risk.expected_orders * limit for limit in ranges.week)
        for name, table in cases.items():
            if pair not in table:
                continue
            case = assess(stock, table[pair].tolist(), config.SHORTAGE_DAYS)
            low = case.expected_orders if name == "Fades" else low
            high = case.expected_orders if name == "Grows" else high
            results.append({
                "product_id": pair[0], "warehouse_id": pair[1], "name": name,
                "expected_orders": case.expected_orders, "short_units": case.short_units,
                "days_of_stock": case.days_of_stock, "lasts_through": _covered(case, today), "level": case.level,
            })
        risks.append({
            "product_id": pair[0], "warehouse_id": pair[1], "stock": stock,
            "expected_orders": risk.expected_orders, "expected_low": low, "expected_high": high,
            "short_units": risk.short_units, "short_low": max(0.0, low - stock), "short_high": max(0.0, high - stock),
            "short_value_inr": risk.short_units * float(row.Unit_Price_INR),
            "days_of_stock": risk.days_of_stock, "lasts_through": _covered(risk, today), "level": risk.level,
        })
    return {"risk_results": pd.DataFrame(risks), "case_results": pd.DataFrame(results)}


def _likely_range(expected: pd.DataFrame, cases: dict, ranges: forecast.Ranges) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Daily orders if demand is low or high over a week. After a jump, the cases are the range."""
    low, high = (expected * limit for limit in ranges.week)
    if cases:
        low[cases["Fades"].columns], high[cases["Grows"].columns] = cases["Fades"], cases["Grows"]
    return low, high


def _supply_rows(
    data: Dataset, expected: pd.DataFrame, low: pd.DataFrame, high: pd.DataFrame,
    arrivals: dict[str, supply.Arrivals], today: pd.Timestamp,
) -> dict:
    results, coming, bars = [], [], []
    for row in data.demand[data.demand.Date == today].itertuples():
        pair, stock = (row.Product_ID, row.Warehouse_ID), int(row.Closing_Stock)
        for name, by_pair in arrivals.items():
            key = {"product_id": pair[0], "warehouse_id": pair[1], "supply": name}
            due = {day: units for day, units in by_pair.get(pair, {}).items() if day <= config.FORECAST_DAYS}
            risk = assess(stock, expected[pair].tolist(), config.SHORTAGE_DAYS, due)
            results.append(key | {"short_units": risk.short_units, "days_of_stock": risk.days_of_stock,
                                  "lasts_through": _covered(risk, today), "level": risk.level})
            coming += [key | {"date": today + timedelta(days=day), "units": units} for day, units in due.items()]
            sure, maybe = runway(stock, low[pair].tolist(), high[pair].tolist(), due)
            bars += [key | {"start_day": start, "end_day": end, "sure": int(is_sure)}
                     for is_sure, periods in ((True, [sure] if sure else []), (False, maybe)) for start, end in periods]
    return {"supply_results": pd.DataFrame(results), "supply_arrivals": pd.DataFrame(coming),
            "runway_bars": pd.DataFrame(bars)}


def _covered(risk, today: pd.Timestamp) -> str | None:
    return f"{today + timedelta(days=risk.full_days):%Y-%m-%d}" if risk.full_days else None


def _insert(conn: sqlite3.Connection, table: str, frame: pd.DataFrame) -> None:
    if frame.empty:
        return
    out = frame.copy()
    for column in out.select_dtypes("datetime"):
        out[column] = out[column].dt.strftime("%Y-%m-%d")
    columns = [c.lower() for c in out.columns]
    rows = out.astype(object).where(out.notna(), None).itertuples(index=False, name=None)
    marks = ", ".join("?" * len(columns))
    conn.executemany(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({marks})", rows)


def main() -> int:
    try:
        counts = run(config.dataset_path(), config.database_path())
    except (IngestError, ValueError) as error:
        print(f"Could not load the data. {error}", file=sys.stderr)
        return 1
    for table, count in counts.items():
        print(f"{table:<18}{count:>6}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
