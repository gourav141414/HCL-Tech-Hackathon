import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import pipeline
from app.api import WebApp


def test_risks_are_ranked_and_match_hand_calculation(client):
    body = client.get("/api/risks").json()
    assert body["as_of"] == "2026-09-28"
    assert [p["product_id"] for p in body["products"]] == ["P108", "P101"]
    p108 = body["products"][0]
    assert p108["short_units"] == 125  # 70 with no stock, 55 with 15 in stock
    assert p108["short_value_inr"] == 12500
    assert [(w["warehouse_id"], w["short_units"], w["lasts_through"], w["level"]) for w in p108["warehouses"]] == [
        ("WH-NORTH", 70, None, "Critical"), ("WH-WEST", 55, "2026-09-29", "Critical")]
    west = body["products"][1]["warehouses"][0]
    assert (west["warehouse_id"], west["lasts_through"], west["level"]) == ("WH-WEST", "2026-10-07", "Watch")


def test_priority_order_is_marked_as_assumed(client, database):
    order = client.get("/api/risks").json()["priority_order"]
    assert (order["product_id"], order["source"], order["due_by_is_assumed"]) == ("P101", "DOC-012", True)
    with sqlite3.connect(database) as conn:
        conn.execute("UPDATE documents SET status = 'Superseded' WHERE document_id = 'DOC-012'")
    assert client.get("/api/risks").json()["priority_order"] is None


def test_filters(client):
    assert [p["product_id"] for p in client.get("/api/risks?product=P101").json()["products"]] == ["P101"]
    critical = client.get("/api/risks?level=Critical").json()["products"]
    assert [p["product_id"] for p in critical] == ["P108"]
    assert client.get("/api/risks?level=High").json()["products"] == []


@pytest.mark.parametrize("query, status", [
    ("product=P999", 404), ("product=banana", 422), ("product=P108'--", 422), ("level=Severe", 422)])
def test_bad_filters(client, query, status):
    assert client.get(f"/api/risks?{query}").status_code == status


def test_data_issues_are_grouped(client):
    issues = {i["code"]: i for i in client.get("/api/data-issues").json()["issues"]}
    assert issues["document_superseded"]["records"] == [{"record": "DOC-013", "detail": "Old transfer policy"}]
    assert all(i["count"] == len(i["records"]) and i["action"] for i in issues.values())


def test_a_late_order_with_a_new_date_is_named(sheets, save, tmp_path, monkeypatch, client):
    late = lambda: next(i for i in client.get("/api/data-issues").json()["issues"] if i["code"] == "po_overdue")["action"]
    assert late() == "Not counted as incoming stock."  # no notice about PO1 yet
    sheets["Operational_Documents"].loc[9] = [
        "DOC-004", "Supplier Notice", "Line stopped", "2026-09-25", "P101 / S201", "Current", "8 to 12 days."]
    pipeline.run(save(sheets), tmp_path / "late.db")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "late.db"))
    assert late().startswith("Not counted as incoming stock, except PO1. ")


def test_brief_is_compared_for_the_key_product_only(client):
    said = [row["data"] for row in client.get("/api/forecasts/P101").json()["brief_checks"]]
    assert said[0].startswith("+0% over the last 14 days and +0% over the last 7")  # 10 orders every day
    assert said[1].startswith("S201 has 100% of all P101 units ordered, and 100% of those")
    assert client.get("/api/forecasts/P108").json()["brief_checks"] == []


def test_supply_cases_for_each_warehouse(sheets, save, tmp_path, monkeypatch, client):
    demand = sheets["Demand_Inventory"]
    empty = (demand.Product_ID == "P108") & (demand.Warehouse_ID == "WH-NORTH")
    demand.loc[demand.index[empty][4::7], "Units_Received"] = 30  # newest first, so the last one was 4 days ago
    sheets["Supplier_Deliveries"].loc[len(sheets["Supplier_Deliveries"])] = [
        "PO4", "S204", "P108", "WH-NORTH", "2026-09-20", "2026-09-29", None, 40, None, 647, "Open", None]
    pipeline.run(save(sheets), tmp_path / "supply.db")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "supply.db"))
    body = client.get("/api/risks").json()
    assert [c["id"] for c in body["supply_cases"]] == ["none", "orders", "weekly"]
    p108 = body["products"][0]
    north = next(w for w in p108["warehouses"] if w["warehouse_id"] == "WH-NORTH")
    assert {case: result["short_units"] for case, result in north["supply"].items()} == {
        "none": north["short_units"], "orders": 70, "weekly": 40}  # PO4 comes after the week, 10 days late like PO3
    assert north["supply"]["none"]["bars"] == [] == north["supply"]["none"]["arrivals"]
    assert north["supply"]["weekly"]["arrivals"] == [
        {"date": "2026-10-01", "units": 30}, {"date": "2026-10-08", "units": 30}]
    assert north["supply"]["weekly"]["bars"] == [
        {"start": 2, "end": 5, "sure": False}, {"start": 9, "end": 12, "sure": False}]
    assert p108["short_by_supply"] == {"none": 125, "orders": 125, "weekly": 95}
    orders = client.get("/api/forecasts/P108").json()["undelivered_orders"]
    assert [(o["po_id"], o["expected_by"]) for o in orders] == [("PO4", "2026-10-09"), ("PO2", None)]


def test_missing_database_says_what_to_do(client, monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "none.db"))
    for path in ("/api/health", "/api/risks", "/api/data-issues"):
        response = client.get(path)
        assert response.status_code == 503
        assert "make data" in response.json()["detail"]
    assert not (tmp_path / "none.db").exists()


def test_empty_database_is_not_ready(client, monkeypatch, tmp_path):
    (tmp_path / "empty.db").touch()
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "empty.db"))
    assert client.get("/api/risks").status_code == 503


def test_requests_at_the_same_time(client):
    """The page asks for risks and data issues together, so requests can switch threads."""
    paths = ["/api/risks", "/api/data-issues"] * 20
    with client, ThreadPoolExecutor(8) as pool:
        assert {r.status_code for r in pool.map(client.get, paths)} == {200}


def test_forecast_for_a_steady_product(client):
    body = client.get("/api/forecasts/P108").json()
    assert (body["jump_ratio"], body["case_meanings"]) == (None, {})
    north, west = body["warehouses"]
    assert (len(west["history"]), len(west["forecast"])) == (42, 14)
    assert west["history"][-1]["date"] == "2026-09-28" and west["forecast"][0]["date"] == "2026-09-29"
    # past weeks were predicted perfectly, so the range has no width
    assert [north[k] for k in ("expected_low", "expected_orders", "expected_high")] == pytest.approx([70, 70, 70])
    assert west["cases"] == []


def test_forecast_after_a_jump_uses_the_cases_as_its_range(sheets, save, tmp_path, monkeypatch, client):
    demand = sheets["Demand_Inventory"]
    demand.loc[(demand.Product_ID == "P101") & (demand.Date > "2026-09-21"), "Customer_Orders"] = 17
    pipeline.run(save(sheets, "jump.xlsx"), tmp_path / "jump.db")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "jump.db"))
    body = client.get("/api/forecasts/P101").json()
    assert body["jump_ratio"] == pytest.approx(1.7)
    west = body["warehouses"][0]  # 95 in stock
    assert [c["name"] for c in west["cases"]] == ["Fades", "Holds", "Grows"]
    assert [west[k] for k in ("expected_low", "expected_orders", "expected_high")] == [
        c["expected_orders"] for c in west["cases"]]
    assert west["forecast"][0]["low"] < west["forecast"][0]["units"] < west["forecast"][0]["high"]
    assert west["short_low"] == 0 < west["short_units"] < west["short_high"]
    jumped = client.get("/api/evaluation").json()["jumped"]
    assert (jumped[0]["product_id"], jumped[0]["range"]) == ("P101", {"inside": 0, "checked": 2})


def test_evaluation_lists_every_method_best_first(client):
    body = client.get("/api/evaluation").json()
    assert len(body["weeks"]) == 6 and len(body["methods"]) == 5
    assert [m["error"] for m in body["methods"]] == sorted(m["error"] for m in body["methods"])
    assert [m["chosen"] for m in body["methods"]].count(True) == 1
    assert body["range"] == {"inside": 24, "checked": 24}


@pytest.mark.parametrize("path, status", [("P999", 404), ("banana", 422)])
def test_unknown_forecasts(client, path, status):
    assert client.get(f"/api/forecasts/{path}").status_code == status


def test_database_from_an_older_version_is_not_ready(client, database):
    with sqlite3.connect(database) as conn:
        conn.execute("DROP TABLE runway_bars")
    assert client.get("/api/risks").status_code == 503


def test_web_app_answers_page_addresses_only(tmp_path):
    (tmp_path / "index.html").write_text("the app")
    web = FastAPI()
    web.mount("/", WebApp(directory=tmp_path, html=True))
    pages = TestClient(web)
    assert pages.get("/products/P108").text == "the app"
    assert [pages.get(p).status_code for p in ("/api/nope", "/missing.js")] == [404, 404]
