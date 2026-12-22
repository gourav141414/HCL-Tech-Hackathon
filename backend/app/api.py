"""HTTP API. Serves stored results only; nothing is calculated during a request."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Path, Query
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as NotFound

from app import answers, backtest, config, db, forecast, options, supply
from app.checks import CATALOGUE
from app.text import day, join

app = FastAPI(title="Supply risk API")
NOT_READY = "No results yet. Run `make data`, then reload."
HISTORY_DAYS = 42


def connection() -> Iterator[sqlite3.Connection]:
    try:
        conn = db.connect_readonly(config.database_path())
    except sqlite3.OperationalError as error:
        raise HTTPException(503, NOT_READY) from error
    with closing(conn):
        yield conn


Conn = Annotated[sqlite3.Connection, Depends(connection)]


def _run(conn: sqlite3.Connection) -> sqlite3.Row:
    tables = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if not tables.issuperset(db.TABLES):  # empty, or made by an older version
        raise HTTPException(503, NOT_READY)
    run = conn.execute("SELECT * FROM analysis_run").fetchone()
    if run is None:
        raise HTTPException(503, NOT_READY)
    return run


@app.get("/api/health")
def health(conn: Conn) -> dict:
    return {"status": "ok", "as_of": _run(conn)["as_of"]}


@app.get("/api/risks")
def risks(
    conn: Conn,
    product: Annotated[str | None, Query(pattern=r"^P\d{3}$")] = None,
    level: Literal["Critical", "High", "Watch", "OK"] | None = None,
) -> dict:
    """Products ranked by 7-day shortage, then by its value. Each lists its warehouses, worst first."""
    run = _run(conn)
    rows = [dict(row) for row in conn.execute(
        "SELECT * FROM risk_results ORDER BY short_units DESC, days_of_stock IS NULL, days_of_stock, warehouse_id"
    )]
    if product and not any(row["product_id"] == product for row in rows):
        raise HTTPException(404, f"Product {product} is not in the data.")

    by_case = _supply(conn)
    groups: dict[str, list[dict]] = {}
    for row in rows:
        row["supply"] = by_case[row["product_id"], row["warehouse_id"]]
        groups.setdefault(row.pop("product_id"), []).append(row)
    products = [
        {
            "product_id": product_id,
            "short_units": sum(w["short_units"] for w in warehouses),
            "short_value_inr": sum(w["short_value_inr"] for w in warehouses),
            "stock": sum(w["stock"] for w in warehouses),
            "short_by_supply": {c: sum(w["supply"][c]["short_units"] for w in warehouses) for c in supply.CASES},
            "warehouses": [w for w in warehouses if level in (None, w["level"])],
        }
        for product_id, warehouses in groups.items()
        if product in (None, product_id)
    ]
    products = [p for p in products if p["warehouses"]]
    products.sort(key=lambda p: (-p["short_units"], -p["short_value_inr"], p["product_id"]))

    order = config.PRIORITY_ORDER
    known = conn.execute(
        "SELECT 1 FROM documents WHERE document_id = ? AND status = 'Current'", (order["source"],)
    ).fetchone()
    return {
        "as_of": run["as_of"],
        "method": run["method"],
        "shortage_days": config.SHORTAGE_DAYS,
        "forecast_days": config.FORECAST_DAYS,
        "priority_order": order if known else None,
        "supply_cases": [{"id": c, "name": name, "meaning": meaning} for c, (name, meaning) in supply.CASES.items()],
        "products": products,
    }


def _supply(conn: sqlite3.Connection) -> dict[tuple[str, str], dict[str, dict]]:
    """For each product and warehouse: the result, deliveries and runway bars in each supply case."""
    found: dict[tuple[str, str], dict[str, dict]] = {}

    def rows(sql: str):
        for row in map(dict, conn.execute(sql)):
            yield (row.pop("product_id"), row.pop("warehouse_id")), row.pop("supply"), row

    for pair, case, row in rows("SELECT * FROM supply_results"):
        found.setdefault(pair, {})[case] = row | {"arrivals": [], "bars": []}
    for pair, case, row in rows("SELECT * FROM supply_arrivals ORDER BY date"):
        found[pair][case]["arrivals"].append(row)
    for pair, case, row in rows("SELECT * FROM runway_bars ORDER BY start_day"):
        found[pair][case]["bars"].append({"start": row["start_day"], "end": row["end_day"], "sure": bool(row["sure"])})
    return found


@app.get("/api/data-issues")
def data_issues(conn: Conn) -> dict:
    """Problems found in the supplied data, grouped by type."""
    run = _run(conn)
    found: dict[str, list[dict]] = {}
    for row in conn.execute("SELECT code, record, detail FROM data_issues ORDER BY id"):
        found.setdefault(row["code"], []).append({"record": row["record"], "detail": row["detail"]})
    actions = {code: action for code, (_, action) in CATALOGUE.items()}
    if counted := [row["po_id"] for row in conn.execute(  # late, but the supplier has reported a new likely date
            "SELECT po_id FROM undelivered_orders WHERE promised_date <= ? AND expected_by IS NOT NULL", (run["as_of"],))]:
        actions["po_overdue"] = (f"Not counted as incoming stock, except {join(counted)}. The supplier reported how late it may be, "
                                 f"so \"{supply.CASES['orders'][0]}\" counts it.")
    return {"issues": [
        {"code": code, "title": title, "action": actions[code], "count": len(found[code]), "records": found[code]}
        for code, (title, _) in CATALOGUE.items() if code in found
    ]}


@app.get("/api/forecasts/{product}")
def forecasts(conn: Conn, product: Annotated[str, Path(pattern=r"^P\d{3}$")]) -> dict:
    """Recent orders, the 14-day forecast with its likely range, and the cases if orders have jumped."""
    run = _run(conn)
    warehouses = [dict(row) for row in conn.execute(
        "SELECT * FROM risk_results WHERE product_id = ? "
        "ORDER BY short_units DESC, days_of_stock IS NULL, days_of_stock, warehouse_id", (product,))]
    if not warehouses:
        raise HTTPException(404, f"Product {product} is not in the data.")

    for warehouse in warehouses:
        pair = (warehouse.pop("product_id"), warehouse["warehouse_id"])
        where = "WHERE product_id = ? AND warehouse_id = ?"
        warehouse["history"] = [dict(row) for row in conn.execute(
            f"SELECT date, customer_orders AS orders FROM demand_inventory {where} "
            "AND date > date(?, ?) ORDER BY date", (*pair, run["as_of"], f"-{HISTORY_DAYS} days"))]
        warehouse["forecast"] = [dict(row) for row in conn.execute(
            f"SELECT date, units, low, high FROM forecasts {where} ORDER BY date", pair)]
        warehouse["cases"] = [dict(row) for row in conn.execute(
            f"SELECT name, expected_orders, short_units, days_of_stock, lasts_through, level "
            f"FROM case_results {where} ORDER BY expected_orders", pair)]

    jump = conn.execute("SELECT ratio FROM jumps WHERE product_id = ?", (product,)).fetchone()
    return {
        "product_id": product,
        "as_of": run["as_of"],
        "method": run["method"],
        "shortage_days": config.SHORTAGE_DAYS,
        "forecast_days": config.FORECAST_DAYS,
        "jump_ratio": jump["ratio"] if jump else None,
        "case_meanings": forecast.CASES if jump else {},
        "warehouses": warehouses,
        "brief_checks": [dict(row) for row in conn.execute(
            "SELECT brief, data FROM brief_checks WHERE product_id = ? ORDER BY position", (product,))],
        "undelivered_orders": [dict(row) for row in conn.execute(
            "SELECT * FROM undelivered_orders WHERE product_id = ? "
            "ORDER BY expected_by IS NULL, expected_by, promised_date", (product,))],
    }


Product = Annotated[str, Path(pattern=r"^P\d{3}$")]


@app.get("/api/options/{product}")
def product_options(conn: Conn, product: Product) -> dict:
    """What a planner could do, suggested next steps, and how much of a priority order we can promise."""
    _run(conn)
    _known(conn, product)

    def rows(sql: str, *values) -> list[dict]:
        return [dict(row) for row in conn.execute(sql, (product, *values))]

    order, rules = config.PRIORITY_ORDER, db.settings(conn)
    return {
        "product_id": product,
        "options": rows("SELECT * FROM options WHERE product_id = ? ORDER BY position"),
        "next_steps": rows("SELECT step, sources FROM next_steps WHERE product_id = ? ORDER BY position"),
        "promise_limits": rows(
            "SELECT * FROM promise_limits WHERE product_id = ? AND due_by = ? ORDER BY warehouse_id DESC", order["due_by"]),
        "keeps_days": {"own": rules["PROMISE_KEEPS_DAYS"], "transfer": rules["TRANSFER_KEEPS_DAYS"]},
    }


@app.get("/api/promise/{product}")
def promise(
    conn: Conn,
    product: Product,
    warehouse: Annotated[str, Query(pattern=r"^WH-[A-Z]+$")],
    quantity: Annotated[int, Query(ge=1, le=100_000)],
    due: date,
) -> dict:
    """Can we promise this many units by this date? Compares the request with stored limits."""
    today = date.fromisoformat(_run(conn)["as_of"])
    _known(conn, product)
    last = today + timedelta(days=config.FORECAST_DAYS)
    if not today < due <= last:
        raise HTTPException(422, f"Choose a date from {today + timedelta(days=1)} to {last}.")
    limit = conn.execute("SELECT * FROM promise_limits WHERE product_id = ? AND warehouse_id = ? AND due_by = ?",
                         (product, warehouse, due.isoformat())).fetchone()
    if limit is None:
        raise HTTPException(404, f"There is no priority order for {product} at {warehouse}.")
    return {"quantity": quantity, "warehouse_id": warehouse, "due_by": due.isoformat(),
            **options.answer_promise(dict(limit), quantity)}


def _known(conn: sqlite3.Connection, product: str) -> None:
    if not conn.execute("SELECT 1 FROM risk_results WHERE product_id = ?", (product,)).fetchone():
        raise HTTPException(404, f"Product {product} is not in the data.")


@app.get("/api/ask")
def ask(conn: Conn, question: Annotated[str, Query(max_length=300)]) -> dict:
    """Answer a planning question from stored results and current documents, with a source for each fact."""
    if len(question.strip()) < 3:
        raise HTTPException(422, "Type a question first.")
    return answers.answer(conn, question.strip(), risks(conn))


@app.get("/api/evaluation")
def evaluation(conn: Conn) -> dict:
    """How the forecast did on past weeks, next to the other methods we tried."""
    run = _run(conn)
    weeks = [row["week"] for row in conn.execute("SELECT DISTINCT week FROM backtest_errors ORDER BY week")]
    error = "SUM(abs_error) / SUM(actual) AS error, SUM(error) / SUM(actual) AS bias"
    methods = [dict(row) for row in conn.execute(
        f"SELECT method AS name, {error} FROM backtest_errors GROUP BY method ORDER BY 2")]
    for method in methods:
        method["chosen"] = method["name"] == run["method"]
        method["weeks"] = [row["error"] for row in conn.execute(
            f"SELECT {error} FROM backtest_errors WHERE method = ? GROUP BY week ORDER BY week", (method["name"],))]

    jumped = []
    for jump in conn.execute("SELECT * FROM jumps ORDER BY product_id").fetchall():
        rows = [dict(row) for row in conn.execute(
            f"""SELECT method AS name, {error},
                       SUM(CASE WHEN week = ? THEN abs_error END) / SUM(CASE WHEN week = ? THEN actual END) AS last_week_error
                FROM backtest_errors WHERE product_id = ? GROUP BY method ORDER BY 2""",
            (weeks[-1], weeks[-1], jump["product_id"]))]
        jumped.append({"product_id": jump["product_id"], "ratio": jump["ratio"], "methods": rows,
                       "range": _range_check(conn, "WHERE product_id = ? AND week = ?", (jump["product_id"], weeks[-1]))})
    return {
        "weeks": weeks,
        "methods": methods,
        "range_share": round(backtest.RANGE[1] - backtest.RANGE[0], 2),
        "range": _range_check(conn),
        "jumped": jumped,
        "weekly_deliveries": {
            "right": run["weekly_right"], "checked": run["weekly_checked"], "size_error": run["weekly_size_error"]},
        "assumptions": _assumptions(conn),
    }


def _assumptions(conn: sqlite3.Connection) -> list[dict]:
    """What the supplied data does not say, so we had to choose."""
    rules, order = db.settings(conn), config.PRIORITY_ORDER
    levels = ", ".join(f"{name} under {days}" for name, days in config.RISK_LEVELS)
    return [
        {"text": f"Each warehouse keeps at least {rules['PROMISE_KEEPS_DAYS']} days of its own forecast before we promise "
                 "its stock to a priority order.", "setting": "PROMISE_KEEPS_DAYS"},
        {"text": f"It keeps {rules['TRANSFER_KEEPS_DAYS']} days before it sends stock to another warehouse. Both rules plan "
                 "for high orders.", "setting": "TRANSFER_KEEPS_DAYS"},
        {"text": f"The {order['product_id']} priority order is due by {day(date.fromisoformat(order['due_by']))}, and comes "
                 "on top of the orders we forecast.", "setting": None},
        {"text": f"Risk levels, in days of stock: {levels}.", "setting": None},
    ]


def _range_check(conn: sqlite3.Connection, where: str = "", values: tuple = ()) -> dict:
    row = conn.execute(f"SELECT SUM(inside) AS inside, SUM(checked) AS checked FROM range_checks {where}", values)
    return dict(row.fetchone())


class WebApp(StaticFiles):
    """Serve the built pages. Addresses like /evidence belong to the page, so they get index.html."""

    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except NotFound as error:
            is_page = "." not in path.rsplit("/", 1)[-1] and not path.startswith("api")
            if error.status_code != 404 or not is_page:
                raise
            return await super().get_response("index.html", scope)


# In the demo, one server gives both the API and the built web app.
_web = config.ROOT / "frontend" / "dist"
if _web.is_dir():
    app.mount("/", WebApp(directory=_web, html=True), name="web")
