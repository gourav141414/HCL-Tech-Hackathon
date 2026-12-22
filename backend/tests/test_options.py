"""Hand-calculated examples. Orders are 10 a day everywhere, so 14 days is 140 and 7 days is 70.

P101 has 500 at WH-NORTH and 95 at WH-WEST. P108 has 0 and 15.
"""

import pytest

from app import pipeline
from app.options import answer_promise

DOCS = {
    "DOC-001": "ALL", "DOC-004": "P101 / S201", "DOC-006": "P101 / S206", "DOC-007": "WH-NORTH",
    "DOC-008": "WH-SOUTH", "DOC-011": "P101 / S201", "DOC-019": "P101 / S206",
}


@pytest.fixture
def results(sheets, save, tmp_path, monkeypatch, client):
    def _run(product="P101", docs=DOCS, status="Current"):
        table = sheets["Operational_Documents"]
        for number, about in docs.items():
            table.loc[len(table)] = [number, "Notice", "Title", "2026-09-25", about, status, "Text."]
        pipeline.run(save(sheets), tmp_path / "options.db")
        monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "options.db"))
        return client.get(f"/api/options/{product}").json()
    return _run


def past_orders(sheets, supplier, days, cost=430, product="P101"):
    table = sheets["Supplier_Deliveries"]
    for i, took in enumerate(days):
        table.loc[len(table)] = [f"{supplier}-{i}", supplier, product, "WH-WEST", "2026-08-01", "2026-08-08",
                                 f"2026-08-{1 + took:02d}", 50, 50, cost, "Delivered on time", None]


def by_kind(body):
    return {option["kind"]: option for option in body["options"]}


def test_transfer_keeps_14_days_and_meets_the_deadline(results):
    move = by_kind(results())["transfer"]
    assert (move["title"], move["units"]) == ("Move stock from WH-NORTH", 360)  # 500 - 140
    assert (move["arrives_by"], move["firm"], move["in_time"]) == ("2026-10-03", 1, "yes")
    assert move["sources"] == "DOC-001, DOC-007"


def test_planning_rules_can_be_changed(results, client, monkeypatch):
    monkeypatch.setenv("PROMISE_KEEPS_DAYS", "9")
    monkeypatch.setenv("TRANSFER_KEEPS_DAYS", " 10 ")
    body = results()
    monkeypatch.setenv("PROMISE_KEEPS_DAYS", "3")  # changed after the results were calculated
    assert by_kind(body)["transfer"]["units"] == 400  # 500 - 100
    west = next(x for x in body["promise_limits"] if x["warehouse_id"] == "WH-WEST")
    assert (west["own_sure"], west["transfer_sure"]) == (5, 400)  # 95 - 90
    assert client.get("/api/options/P101").json()["keeps_days"] == {"own": 9, "transfer": 10}
    asked = client.get("/api/ask", params={"question": "How much can we promise?"}).json()
    assert "keeps at least 9 days of its own forecast, and 10 days before" in str(asked)
    assumed = client.get("/api/evaluation").json()["assumptions"]
    assert "at least 9 days" in assumed[0]["text"] and "keeps 10 days" in assumed[1]["text"]


def test_a_short_rule_still_keeps_enough_to_the_due_date(results, monkeypatch):
    monkeypatch.setenv("PROMISE_KEEPS_DAYS", "0")
    west = next(x for x in results()["promise_limits"] if x["warehouse_id"] == "WH-WEST")
    assert west["own_sure"] == 35  # due in 6 days, so 95 - 60


@pytest.mark.parametrize("value", ["15", "-1", "7.5", "a week"])
def test_a_bad_planning_rule_stops_the_load(sheets, save, database, monkeypatch, capsys, value):
    monkeypatch.setenv("DATASET_PATH", str(save(sheets)))
    monkeypatch.setenv("DATABASE_PATH", str(database))
    monkeypatch.setenv("PROMISE_KEEPS_DAYS", value)
    assert pipeline.main() == 1
    assert f"PROMISE_KEEPS_DAYS must be a whole number of days from 0 to 14, not {value}." in capsys.readouterr().err
    assert not database.exists()


def test_no_transfer_when_every_warehouse_is_short(results):
    body = results("P108")
    move = by_kind(body)["transfer"]
    assert (move["units"], move["arrives_by"], move["in_time"]) == (0, None, None)
    assert move["check_first"] == "No warehouse has P108 to spare."
    assert body["options"][-1] == move  # listed last
    assert body["next_steps"][0]["step"] == "Escalate the P108 shortage today: about 125 units by 5 Oct."
    assert body["promise_limits"] == []


def test_doubtful_stock_is_flagged_and_left_out_of_what_is_sure(sheets, results):
    demand = sheets["Demand_Inventory"]
    north = (demand.Product_ID == "P101") & (demand.Warehouse_ID == "WH-NORTH")
    demand.loc[north & (demand.Date > "2026-09-22"), "Units_Received"] = 50  # 6 days in a row, no supplier delivery
    body = results()
    assert "300 of its 500 units are doubtful" in by_kind(body)["transfer"]["check_first"]
    assert body["next_steps"][0]["step"] == "Count P101 at WH-NORTH. 300 units are doubtful."
    west = next(x for x in body["promise_limits"] if x["warehouse_id"] == "WH-WEST")
    assert (west["own_sure"], west["transfer_sure"], west["transfer_max"]) == (25, 60, 360)


def test_supplier_options_and_their_order(sheets, results):
    past_orders(sheets, "S206", [7, 13], cost=537.5)
    past_orders(sheets, "S205", [6, 8, 8, 9, 11])
    past_orders(sheets, "S203", [5, 9, 9, 9, 9])  # quickest once, but slower as a rule
    past_orders(sheets, "S201", [5, 5, 5, 5, 5])  # quickest, but has reported a delay
    past_orders(sheets, "S202", [5, 5])  # too few to judge
    body = results()
    assert [(o["kind"], o["supplier_id"], o["in_time"]) for o in body["options"]] == [
        ("transfer", None, "yes"), ("wait", "S201", "maybe"), ("offer", "S206", "maybe"), ("order", "S205", "maybe")]
    options = by_kind(body)
    assert (options["wait"]["arrives_from"], options["wait"]["arrives_by"]) == ("2026-09-29", "2026-10-03")
    assert (options["offer"]["arrives_from"], options["offer"]["arrives_by"]) == ("2026-10-02", "2026-10-07")
    assert options["offer"]["extra_cost"] == "INR 107.50 a unit, 25% more"
    assert "took 7 to 13 days" in options["offer"]["check_first"]
    assert (options["order"]["arrives_from"], options["order"]["arrives_by"]) == ("2026-10-04", "2026-10-09")


def test_out_of_date_notices_are_not_used(results):
    body = results(status="Superseded")
    assert set(by_kind(body)) == {"transfer", "chase"}  # no offer, and the late order has no new date
    assert all("DOC-0" not in option["sources"] for option in body["options"])


@pytest.mark.parametrize("due, own, transfer, send_by", [
    ("2026-10-02", 25, 0, None),           # a transfer needs 5 days
    ("2026-10-03", 25, 360, "28 Sep"),
    ("2026-10-05", 25, 360, "30 Sep"),
    ("2026-10-07", 5, 360, "2 Oct"),  # usual customers need 9 days of stock by then
    ("2026-10-12", 0, 360, "7 Oct"),
])
def test_promise_limits_by_date(results, client, due, own, transfer, send_by):
    results()
    body = client.get(f"/api/promise/P101?warehouse=WH-WEST&quantity=9999&due={due}").json()
    assert (body["status"], body["most"], body["by_transfer"]) == ("no", own + transfer, transfer)
    sent = [note for note in body["notes"] if note.startswith("Send")]
    assert (f"by {send_by}." in sent[0]) if send_by else sent == []


LIMIT = {"warehouse_id": "WH-WEST", "due_by": "2026-10-04", "own_sure": 25, "own_max": 25, "transfer_sure": 60,
         "transfer_max": 360, "origins": "WH-NORTH", "send_by": "2026-09-29", "weekend_source": None}


@pytest.mark.parametrize("quantity, status, own, transfer", [
    (1, "yes", 1, 0), (25, "yes", 25, 0),
    (26, "transfer", 25, 1), (85, "transfer", 25, 60),
    (86, "count", 25, 61), (385, "count", 25, 360),
    (386, "no", 25, 360),
])
def test_promise_boundaries(quantity, status, own, transfer):
    answer = answer_promise(LIMIT, quantity)
    assert (answer["status"], answer["from_own_stock"], answer["by_transfer"]) == (status, own, transfer)


def test_promise_notes():
    assert answer_promise(LIMIT, 26)["notes"] == [
        "Send 1 unit from WH-NORTH by 29 Sep. An urgent transfer needs the logistics manager's approval."]
    weekend = answer_promise(LIMIT | {"warehouse_id": "WH-SOUTH", "weekend_source": "DOC-008"}, 26)
    assert "WH-SOUTH must agree first (DOC-008)" in weekend["notes"][-1]
    empty = LIMIT | {"own_sure": 0, "own_max": 0, "transfer_sure": 0, "transfer_max": 0, "send_by": None}
    assert answer_promise(empty, 1)["answer"] == "No. WH-WEST has none to spare by 4 Oct."


def test_weekend_arrival_needs_agreement_at_wh_south(sheets, results):
    demand = sheets["Demand_Inventory"]
    demand.loc[(demand.Product_ID == "P101") & (demand.Warehouse_ID == "WH-WEST"), "Warehouse_ID"] = "WH-SOUTH"
    body = results()
    assert "WH-SOUTH must agree first" in by_kind(body)["transfer"]["check_first"]
    limits = {x["warehouse_id"]: x["weekend_source"] for x in body["promise_limits"]}
    assert limits == {"WH-SOUTH": "DOC-008", "WH-NORTH": None}


@pytest.mark.parametrize("query, status", [
    ("P101?warehouse=WH-WEST&quantity=0&due=2026-10-04", 422),
    ("P101?warehouse=WH-WEST&quantity=2.5&due=2026-10-04", 422),
    ("P101?warehouse=WH-WEST&quantity=100001&due=2026-10-04", 422),
    ("P101?warehouse=WH-WEST&quantity=5&due=2026-09-28", 422),  # today
    ("P101?warehouse=WH-WEST&quantity=5&due=2026-10-13", 422),  # past the forecast
    ("P101?warehouse=WH-WEST&quantity=5&due=soon", 422),
    ("P101?warehouse=west&quantity=5&due=2026-10-04", 422),
    ("P101?warehouse=WH-EAST&quantity=5&due=2026-10-04", 404),
    ("P108?warehouse=WH-WEST&quantity=5&due=2026-10-04", 404),  # no priority order for P108
    ("P999?warehouse=WH-WEST&quantity=5&due=2026-10-04", 404),
])
def test_bad_promise_requests(client, query, status):
    response = client.get(f"/api/promise/{query}")
    assert response.status_code == status and response.json()["detail"]


def test_unknown_product_has_no_options(client):
    assert client.get("/api/options/P999").status_code == 404
    assert client.get("/api/options/banana").status_code == 422
