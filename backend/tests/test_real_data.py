"""Checks the supplied dataset. Skipped where it is absent, because it is not in Git."""

from collections import Counter

import pytest
from fastapi.testclient import TestClient

from app import backtest, config, pipeline
from app.api import app
from app.checks import find_issues
from app.forecast import METHOD, jumps, order_table
from app.ingest import read_workbook

DATASET = config.ROOT / "data" / "supply_chain_dataset.xlsx"
pytestmark = pytest.mark.skipif(not DATASET.is_file(), reason="supplied dataset not present")


def test_row_counts(database):
    counts = pipeline.run(DATASET, database)
    assert (counts["demand_inventory"], counts["purchase_orders"], counts["documents"]) == (2700, 540, 20)
    assert (counts["risk_results"], counts["forecasts"]) == (30, 420)


def test_known_problems_are_found():
    issues = find_issues(read_workbook(DATASET))
    count = Counter(code for code, _, _ in issues)
    assert count["missing_orders"] == 37
    assert count["missing_receipts"] == 22
    assert count["po_unconfirmed"] == 11
    assert count["document_superseded"] == 2
    assert count["stock_arithmetic"] == 0
    implied = [d for c, _, d in issues if c == "missing_receipts" and not d.endswith(" 0 units")]
    assert sorted(implied) == ["Stock change implies 217 units", "Stock change implies 240 units"]


def test_reported_accuracy():
    """The figures quoted in the docs and the pitch. Update them there if this fails."""
    orders = order_table(read_workbook(DATASET).demand)
    errors, checks, _ = backtest.run(orders)
    total = errors.groupby("method")[["abs_error", "actual"]].sum()
    share = (total.abs_error / total.actual).round(3).to_dict()
    assert share == {
        METHOD: 0.116, "Poisson regression (ML)": 0.116, "Gradient boosting (ML)": 0.118,
        "Average of the last 7 days": 0.137, "Same day last week": 0.148}
    assert (checks.inside.sum(), checks.checked.sum()) == (140, 180)


def test_only_p101_has_jumped_and_only_at_the_end():
    orders = order_table(read_workbook(DATASET).demand)
    found = {str(orders.index[n - 1].date()): list(jumps(orders.iloc[:n])) for n in range(35, len(orders) + 1)}
    assert {day: names for day, names in found.items() if names} == {
        "2026-09-25": ["P101"], "2026-09-26": ["P101"], "2026-09-27": ["P101"], "2026-09-28": ["P101"]}


def test_supply_cases_match_the_pitch(database, monkeypatch):
    pipeline.run(DATASET, database)
    monkeypatch.setenv("DATABASE_PATH", str(database))
    client = TestClient(app)
    products = client.get("/api/risks").json()["products"]
    short = {p["product_id"]: [round(p["short_by_supply"][c]) for c in ("none", "orders", "weekly")] for p in products}
    assert (short["P108"], short["P109"], short["P101"]) == ([867, 867, 305], [838, 525, 246], [0, 0, 0])
    for case in ("none", "orders", "weekly"):  # P108 is the most short whatever arrives
        assert max(products, key=lambda p: p["short_by_supply"][case])["product_id"] == "P108"

    options = client.get("/api/options/P101").json()
    assert [(o["title"], o["units"], o["arrives_from"], o["arrives_by"], o["in_time"]) for o in options["options"]] == [
        ("Move stock from WH-NORTH", 1254, "2026-10-03", "2026-10-03", "yes"),
        ("Wait for S201, order PO10471", 142, "2026-09-29", "2026-10-03", "maybe"),
        ("Buy from S206", None, "2026-10-02", "2026-10-07", "maybe"),
        ("Order from S205", None, "2026-10-04", "2026-10-09", "maybe"),
        ("Wait for S201, order PO10271", 102, "2026-10-09", "2026-10-13", "no")]
    limits = {x["warehouse_id"]: (x["own_sure"], x["own_max"], x["transfer_sure"], x["transfer_max"])
              for x in options["promise_limits"]}
    assert limits == {"WH-WEST": (0, 0, 440, 1254), "WH-SOUTH": (79, 79, 440, 1254), "WH-NORTH": (757, 1571, 0, 0)}
    chase = next(o for o in client.get("/api/options/P108").json()["options"] if o["kind"] == "chase")
    assert chase["units"] == 196
    for product in products:  # out-of-date documents are never used as evidence
        found = client.get(f"/api/options/{product['product_id']}").json()
        cited = " ".join(row["sources"] for row in found["options"] + found["next_steps"])
        assert "DOC-005" not in cited and "DOC-013" not in cited

    def ask(question):
        return client.get("/api/ask", params={"question": question}).json()

    main = ask("Which product is most at risk next week, what do the latest supplier communications tell us, "
               "and what practical options should we consider before the customer deadline?")
    parts = {part["name"]: part["facts"] for part in main["parts"]}
    assert main["headline"] == "P108 is most at risk: about 867 units short by 5 Oct."
    assert [f["sources"][0]["document_id"] for f in parts["Suppliers say"]] == ["DOC-019", "DOC-011", "DOC-006", "DOC-004"]
    assert [s["document_id"] for s in parts["Gaps and conflicts"][-1]["sources"]] == ["DOC-005", "DOC-013"]
    assert "S206 says 4 to 9 days, but its past P101 orders took 7 to 13." in [f["text"] for f in parts["Gaps and conflicts"]]
    assert ask("How much can we promise the customer?")["headline"] == (
        "We can promise 440 to 757 units of P101 by 4 Oct, depending on the warehouse.")

    late = next(i for i in client.get("/api/data-issues").json()["issues"] if i["code"] == "po_overdue")
    assert late["count"] == 9 and "except PO10471." in late["action"]
    assert [row["data"] for row in client.get("/api/forecasts/P101").json()["brief_checks"]] == [
        "+45% over the last 14 days and +70% over the last 7, each against the four weeks before",
        "S201 has 23% of all P101 units ordered, and 32% of those ordered in the last 30 days"]
    value = {p["product_id"]: round(p["short_value_inr"], -3) for p in products}
    assert (value["P108"], value["P109"]) == (893000, 908000)  # P109 is ahead by value

    weekly = client.get("/api/evaluation").json()["weekly_deliveries"]
    assert (weekly["right"], weekly["checked"], round(weekly["size_error"], 2)) == (175, 180, 0.17)


def test_promotions_have_no_clear_effect():
    """The Evidence page says so. Compares each promotion day with the two weeks either side of it."""
    demand = read_workbook(DATASET).demand
    demand = demand[~((demand.Product_ID == "P101") & (demand.Date > "2026-09-21"))]  # leave out the jump
    usual = demand.groupby(["Product_ID", "Warehouse_ID"]).Customer_Orders.transform(
        lambda orders: orders.rolling(29, center=True, min_periods=15).mean())
    share = demand.Customer_Orders / usual
    share /= share.groupby(demand.Date.dt.day_of_week).transform("mean")
    promoted = share[demand.Promotion_Flag == 1].dropna()
    assert len(promoted) > 300 and promoted.mean() == pytest.approx(1, abs=0.01)
