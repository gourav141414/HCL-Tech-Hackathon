"""The Ask page: what a question means, which documents match, and what the answer says."""

from datetime import date

import pytest

from app import pipeline, questions
from app.config import ROOT
from app.ingest import read_workbook
from tests.test_options import DOCS

MAIN = ("Which product is most at risk next week, what do the latest supplier communications tell us, and what practical "
        "options should we consider before the customer deadline?")

# Our own test questions. The last three shortage questions were missed at first, and led to extra key phrases.
SHORTAGE = """What's going to run out first?|What should I do about P108?|Is P109 at risk?|Which items are short next week?
Do we have a shortage of P107?|What are my options for P110?|What needs attention today?|Will P102 run out?
Tell me the riskiest product for the coming week|Where are we going to be short of stock?|How bad is the P108 shortage?
What can we do about P109 before it runs out?|Which product should we worry about most?|What are the options for P101?
Show me the products most likely to have a stockout|What is going to be out of stock next week?|How short is P107?
Which product has the biggest shortage?|Should I be worried about P104?|Is there enough stock of P106?
What are the top supply risks right now?|How do we fix the P110 shortage?|Which warehouses are running low?
What options do we have before we run out of P107?|Are any products about to run out?|Is P103 low on stock?
What should the planner do about P109?|What is the risk for P105 next week?|Any stock-outs coming up?
Which SKU is in the most trouble?|Which product needs action first?|Which product is most urgent?"""
PROMISE = """Can we meet the P101 customer order?|How many P101 can we promise by 4 October?|Will we make the customer deadline?
Can we promise 300 units from WH-WEST?|What can I tell the priority customer?|Can we ship 500 units to the customer by Sunday?
Can we fulfil the important customer order on time?|How much P101 is safe to promise?|Can we commit to 800 units by 4 Oct?
Is the P101 deadline at risk?|Could we deliver 1,000 units from WH-NORTH?|Can we still make the P101 commitment?
Are we able to keep our commitment to the priority customer?|Will the priority order arrive on time?
How many units can I offer the customer?|Can we promise 1,200 units by 3 October?|What can we safely promise from WH-SOUTH?
Is it possible to deliver 450 P101 to the customer in time?|Can we honour the P101 order?|How much can we promise the customer?
Can WH-NORTH supply 700 units for the priority order?|Will we miss the customer deadline?
What delivery date can we commit to for P101?|Is 600 units by 4 Oct realistic for the customer?"""
NEITHER = """What is the weather in Pune?|Hello|Who is the CEO of HCLTech?|What is the transfer policy?|What did S201 say?
How accurate is the forecast?|How much did we sell in July?|Write me a poem about warehouses|Does S206 charge more?
Who approves purchases?|Can WH-SOUTH receive goods on a Saturday?|What is 12 times 7?|How many suppliers do we have?
Translate this page into Hindi|Which supplier is the cheapest?|What did S206 offer?|What time is it?|Tell me a joke
Why was the old transfer policy replaced?|What was the average order size in August?|Do weekend deliveries need approval?
Who won the cricket match?|What is S201's latest update?|Which policy covers transfers?|What is the unit price of P105?
Who has to approve a purchase from S206?|How does the forecast work?|Thanks!|Can you book me a flight?
What happened to sales in August?|Is there a rule for weekend arrivals?"""


def read(text):
    return questions.read(text, date(2026, 9, 28), ["WH-NORTH", "WH-SOUTH", "WH-WEST"])


@pytest.mark.parametrize("kind, text", [
    (kind, text) for kind, block in (("shortage", MAIN), ("shortage", SHORTAGE), ("promise", PROMISE), (None, NEITHER))
    for text in block.replace("\n", "|").split("|")])
def test_question_kinds(kind, text):
    assert read(text).kind == kind


@pytest.mark.parametrize("text, quantity, warehouse, due", [
    ("Can we promise 300 units from WH-WEST by 2 October?", 300, "WH-WEST", date(2026, 10, 2)),
    ("Can we promise 1,200 P101 by Oct 3rd from the north?", 1200, "WH-NORTH", date(2026, 10, 3)),
    ("Can we promise P101 within 7 days?", None, None, None),
    ("Can we promise 25% more?", None, None, None),
    ("Can we promise 0 units?", None, None, None),
    ("Can we promise 50 by 31 September?", 50, None, None),  # no such date
    ("p108 or P109 at risk? P108?", None, None, None),
])
def test_question_details(text, quantity, warehouse, due):
    found = read(text)
    assert (found.quantity, found.warehouse, found.due) == (quantity, warehouse, due)


def test_products_are_read_once_in_order():
    assert read("p108 or P109 at risk? P108?").products == ["P108", "P109"]


@pytest.fixture
def ask(sheets, save, tmp_path, monkeypatch, client):
    def _ask(question, status="Current"):
        table = sheets["Operational_Documents"]
        for number, about in DOCS.items():
            kind = "Supplier Notice" if "/" in about else "Policy"
            table.loc[len(table)] = [number, kind, f"Title {number}", f"2026-09-{number[-2:]}", about, status, f"Text of {number}. More."]
        pipeline.run(save(sheets), tmp_path / "ask.db")
        monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "ask.db"))
        return client.get("/api/ask", params={"question": question}).json()
    return _ask


def part(body, name):
    return [fact["text"] for p in body["parts"] if p["name"] == name for fact in p["facts"]]


def test_main_question(ask):
    body = ask(MAIN)
    assert body["headline"] == "P108 is most at risk: about 125 units short by 5 Oct."  # 0 + 15 in stock, 140 orders
    assert body["second"].startswith("P101 has the customer deadline. Every warehouse lasts to 4 Oct")
    assert part(body, "Confirmed")[0] == "P108 has 15 units in stock: 15 in WH-WEST and 0 in WH-NORTH."
    assert any(text.startswith("P101: Every warehouse lasts to 4 Oct") for text in part(body, "Estimate"))
    assert part(body, "Suppliers say")[0] == "Title DOC-019, 19 Sep"  # newest first
    assert part(body, "Options")[0] == "Escalate the P108 shortage today: about 125 units by 5 Oct."
    gaps = " ".join(part(body, "Gaps and conflicts"))
    assert "current supplier message about P108" in gaps and "quantity, warehouse and exact date are not given" in gaps


def test_a_product_that_is_not_short(ask):
    body = ask("Will P101 or P108 run out?")
    assert body["headline"] == "P101 is not expected to run short by 5 Oct. P108 could be about 125 units short by 5 Oct."
    assert body["read_as"] == "Will P101 or P108 run short, and what can we do?"


def test_stock_that_ends_before_the_deadline(sheets, ask):
    demand = sheets["Demand_Inventory"]
    west = (demand.Product_ID == "P101") & (demand.Warehouse_ID == "WH-WEST")
    demand.loc[west & (demand.Date == demand.Date.max()), "Closing_Stock"] = 35  # 3 full days: lasts to 1 Oct
    body = ask("Is the P101 order safe for the customer?")
    assert body["second"] == "WH-WEST could run out before 4 Oct, even without the priority order."


def test_every_fact_has_a_source_we_can_open(ask):
    body = ask(MAIN)
    cited = {d["document_id"] for d in body["documents"]}
    for p in body["parts"]:
        for fact in p["facts"]:
            assert fact["sources"] or fact["text"].startswith("None of the"), fact["text"]
            assert all(s["href"] or s["document_id"] in cited for s in fact["sources"])
            if p["name"] != "Gaps and conflicts":  # out-of-date documents may only be named as not used
                assert "DOC-013" not in [s["document_id"] for s in fact["sources"]]


def test_old_supplier_messages_are_not_quoted(ask):
    body = ask("Is P101 at risk?", status="Superseded")
    assert part(body, "Suppliers say") == []
    assert "current supplier message about P101" in part(body, "Gaps and conflicts")[0]
    assert "Title DOC-004" in part(body, "Gaps and conflicts")[-1]


@pytest.mark.parametrize("question, read_as, headline", [
    ("How much can we promise?", "How much P101 can we promise by 4 Oct?",
     "We can promise 385 to 430 units of P101 by 4 Oct, depending on the warehouse."),  # 25 + 360, and 500 - 70
    ("Can we promise 25 units?", "Can we promise 25 units of P101 by 4 Oct?", "Yes, from WH-WEST or WH-NORTH."),
    ("Can we promise 26 units?", "Can we promise 26 units of P101 by 4 Oct?",
     "Yes, from WH-NORTH. From WH-WEST, only with a transfer."),
    ("Can we promise 431 units?", "Can we promise 431 units of P101 by 4 Oct?",
     "Not in full by 4 Oct. The most one warehouse could promise is 430 units."),
    ("Can we promise 300 units from WH-WEST by 2 October?", "Can we promise 300 units of P101 from WH-WEST by 2 Oct?",
     "Not in full by 2 Oct. The most we could promise is 25."),
])
def test_promises(ask, question, read_as, headline):
    body = ask(question)
    assert (body["read_as"], body["headline"]) == (read_as, headline)


def test_a_date_outside_the_forecast_is_explained(ask):
    body = ask("Can we promise 20 units by 20 October?")
    assert "by 4 Oct" in body["read_as"]
    assert part(body, "Gaps and conflicts")[0] == "We can only check dates from 29 Sep to 12 Oct, so this answer uses 4 Oct."


def test_a_promise_for_a_product_without_an_order(ask):
    body = ask("Can we promise 50 units of P108?")
    assert body["read_as"] == "Will P108 run short, and what can we do?"
    assert part(body, "Gaps and conflicts")[0] == "The data has no priority customer order for P108."


def test_unknown_product(ask):
    body = ask("Is P999 at risk?")
    assert (body["read_as"], body["headline"], body["parts"]) == (None, "P999 is not in the data.", [])


def test_unsupported_question(ask):
    body = ask("Tell me a joke")
    assert (body["read_as"], body["headline"], body["parts"]) == (None, "We cannot answer that question.", [])


@pytest.mark.parametrize("question", ["", "  ", "?", "x" * 301])
def test_bad_questions(client, question):
    assert client.get("/api/ask", params={"question": question}).status_code == 422


def test_question_text_is_never_run_or_repeated(ask):
    body = ask("Is P108 at risk? '; DROP TABLE forecasts; -- <script>alert(1)</script>")
    assert body["headline"].startswith("P108") and "script" not in str(body)


DATASET = ROOT / "data" / "supply_chain_dataset.xlsx"


@pytest.fixture(scope="module")
def real_documents():
    documents = read_workbook(DATASET).documents
    return documents.rename(columns=str.lower).to_dict("records")


@pytest.mark.skipif(not DATASET.is_file(), reason="supplied dataset not present")
@pytest.mark.parametrize("question, expected", [
    ("What is the transfer policy?", "DOC-001"), ("What did S201 say?", "DOC-004"), ("What did S201 say?", "DOC-011"),
    ("Who can approve a purchase at a premium?", "DOC-017"), ("How should we escalate a shortage?", "DOC-009"),
    ("What is S206's lead time?", "DOC-019"), ("Can we use sales during a stockout as demand?", "DOC-010"),
    ("Is S203 reliable?", "DOC-016"), ("Can WH-SOUTH receive goods on a Saturday?", "DOC-008"),
    ("Is S202 having capacity problems?", "DOC-015"), ("Rules for using alternative suppliers", "DOC-003"),
    ("Does S206 charge more?", "DOC-006"), ("Do weekend deliveries need approval?", "DOC-008"), ("What must a planner check before promising delivery?", "DOC-002"),
    ("How much stock must WH-NORTH keep back?", "DOC-007"), ("When receipts don't match shipments?", "DOC-014"),
    ("What time is it?", None), ("What is 12 times 7?", None), ("Tell me a joke", None), ("Who won the cricket match?", None),
])
def test_document_search(real_documents, question, expected):
    found = questions.closest_documents(question, real_documents)
    assert (expected in [d["document_id"] for d in found]) if expected else found == []
