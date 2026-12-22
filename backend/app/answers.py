"""Answer two planning questions from stored results and current documents.

Every fact names its source. Supplier messages are quoted, not reworded, and no AI writes any of this.
"""

import sqlite3
from datetime import date, timedelta

from app import config, db, forecast, options, questions
from app.questions import Question
from app.text import count, dates, day, join, units

PARTS = {
    "Confirmed": "From stock and order records",
    "Estimate": "From our forecast, and could change",
    "Suppliers say": "In their own words, newest first",
    "Options": "What the planner could do",
    "Gaps and conflicts": "What is missing or does not agree",
    "Closest documents": "Current documents that share words with the question",
}


def answer(conn: sqlite3.Connection, text: str, risks: dict) -> dict:
    """`risks` is what /api/risks returns: every product, the most short first."""
    documents = {row["document_id"]: dict(row) for row in conn.execute("SELECT * FROM documents")}
    known = {p["product_id"]: p for p in risks["products"]}
    warehouses = sorted({w["warehouse_id"] for p in known.values() for w in p["warehouses"]})
    asked = questions.read(text, date.fromisoformat(risks["as_of"]), warehouses)
    order = risks["priority_order"]
    writer = _Writer(conn, risks, known, documents, order)

    unknown = [p for p in asked.products if p not in known]
    if unknown:
        return writer.no_answer(f"{join(unknown)} {'is' if len(unknown) == 1 else 'are'} not in the data.")
    if asked.kind is None:
        return writer.no_answer("We cannot answer that question.", search=text)
    if asked.kind == "promise" and order and asked.products in ([], [order["product_id"]]):
        return writer.promise(asked)
    return writer.shortage(asked.products, no_order=asked.kind == "promise")


class _Writer:
    def __init__(self, conn, risks: dict, known: dict, documents: dict, order: dict | None):
        self.conn, self.risks, self.known, self.documents, self.order = conn, risks, known, documents, order
        self.week_end = day(date.fromisoformat(risks["as_of"]) + timedelta(days=risks["shortage_days"]))
        self.parts: dict[str, list[dict]] = {name: [] for name in PARTS}

    def shortage(self, products: list[str], no_order: bool = False) -> dict:
        priority = self.order["product_id"] if self.order else None
        top = self.risks["products"][0]
        second = None
        if products:
            read_as = f"Will {join(products, 'or')} run short, and what can we do?"
            headline = " ".join(self._outlook(p) for p in products)
        else:
            read_as = "Which product is most at risk, and what can we do?"
            headline = f"No product is expected to run short by {self.week_end}."
            if top["short_units"] > 0:
                headline = f"{top['product_id']} is most at risk: about {units(top['short_units'])} short by {self.week_end}."
            products = list(dict.fromkeys(p for p in (top["product_id"], priority) if p))
        if priority in products:
            second = f"{priority} has the customer deadline. {self._cover()}"
        if no_order:
            self._add("Gaps and conflicts", f"The data has no priority customer order for {join(products, 'or')}.")
        return self._finish(read_as, headline, second, products)

    def promise(self, asked: Question) -> dict:
        product, due = self.order["product_id"], date.fromisoformat(self.order["due_by"])
        rows = self._rows("SELECT * FROM promise_limits WHERE product_id = ?", product)
        possible = sorted({row["due_by"] for row in rows})
        if asked.due and asked.due.isoformat() in possible:
            due = asked.due
        elif asked.due:
            self._add("Gaps and conflicts", f"We can only check dates from {day(possible[0])} to {day(possible[-1])}, "
                      f"so this answer uses {day(due)}.")
        limits = [r | {"sure": r["own_sure"] + r["transfer_sure"], "most": r["own_max"] + r["transfer_max"]}
                  for r in rows if r["due_by"] == due.isoformat() and asked.warehouse in (None, r["warehouse_id"])]
        limits.sort(key=lambda r: (r["sure"], r["warehouse_id"]))
        by = day(due)
        place = f" from {asked.warehouse}" if asked.warehouse else ""

        if asked.quantity is None:
            read_as = f"How much {product} can we promise{place} by {by}?"
            low, high = limits[0]["sure"], limits[-1]["sure"]
            headline = f"We can promise {units(high)} of {product}{place} by {by}."
            if low != high:
                headline = f"We can promise {low:,} to {units(high)} of {product} by {by}, depending on the warehouse."
        else:
            read_as = f"Can we promise {units(asked.quantity)} of {product}{place} by {by}?"
            headline = self._can_promise(asked.quantity, limits, by)
        for r in limits:
            text = f"{r['warehouse_id']}: {units(r['sure'])}"
            text += f", or {r['most']:,} if the doubtful stock is really there." if r["most"] > r["sure"] else "."
            if r["transfer_max"]:
                text += f" Any stock from {r['origins']} must leave by {day(r['send_by'])}."
            self._add("Estimate", text, (f"{product} promise limits", f"/products/{product}"))
        if len(limits) > 1:
            self._add("Estimate", "The warehouses share the same spare stock, so these cannot be added together.",
                      (f"{product} promise limits", f"/products/{product}"))
        rules = db.settings(self.conn)
        self._add("Estimate", f"We assume each warehouse keeps at least {rules['PROMISE_KEEPS_DAYS']} days of its own forecast, "
                  f"and {rules['TRANSFER_KEEPS_DAYS']} days before it sends stock to another.", ("Our assumptions", "/evidence"))
        return self._finish(read_as, headline, self._cover(), [product])

    def no_answer(self, headline: str, search: str = "") -> dict:
        for d in questions.closest_documents(search, list(self.documents.values())):
            self._quote("Closest documents", d)
        if self.parts["Closest documents"]:
            headline = "We cannot answer that directly, but these documents may help."
        return self._result(None, headline, "This page covers shortages, options and the priority customer order.")

    def _finish(self, read_as: str, headline: str, second: str | None, products: list[str]) -> dict:
        for product in products:
            self._confirmed(product)
            self._estimates(product)
        self._supplier_messages(products)
        for product in products:
            self._options(product)
            self._conflicts(product)
        if any(self._rows("SELECT 1 FROM options WHERE product_id = ?", p) for p in products):
            self._add_first_sentence("Options", "DOC-017")
        self._old_documents(products)
        return self._result(read_as, headline, second)

    def _outlook(self, product: str) -> str:
        short = self.known[product]["short_units"]
        if short > 0:
            return f"{product} could be about {units(short)} short by {self.week_end}."
        return f"{product} is not expected to run short by {self.week_end}."

    def _cover(self) -> str:
        """Does stock last to the customer deadline, in every case we have?"""
        product, due = self.order["product_id"], self.order["due_by"]
        rows = self._rows("SELECT warehouse_id, days_of_stock, lasts_through FROM case_results WHERE product_id = ?", product)
        cases = "in all three cases" if rows else "in our forecast"
        rows = rows or self._rows(
            "SELECT warehouse_id, days_of_stock, lasts_through FROM risk_results WHERE product_id = ?", product)
        out = sorted({r["warehouse_id"] for r in rows if r["days_of_stock"] is not None and (r["lasts_through"] or "") < due})
        if out:
            return f"{join(out)} could run out before {day(due)}, even without the priority order."
        return f"Every warehouse lasts to {day(due)} {cases}, before counting the priority order."

    def _can_promise(self, quantity: int, limits: list[dict], by: str) -> str:
        if len(limits) == 1:
            return options.answer_promise(limits[0], quantity)["answer"]
        own = [r["warehouse_id"] for r in limits if r["own_sure"] >= quantity]
        moved = [r["warehouse_id"] for r in limits if r["own_sure"] < quantity <= r["sure"]]
        if own:
            return f"Yes, from {join(own, 'or')}." + (f" From {join(moved, 'or')}, only with a transfer." if moved else "")
        if moved:
            return f"Yes, from {join(moved, 'or')}, but only with a transfer."
        most = max(r["most"] for r in limits)
        if most >= quantity:
            return "Only if the doubtful stock is really there. Count it before promising."
        return f"Not in full by {by}. The most one warehouse could promise is {units(most)}."

    def _confirmed(self, product: str) -> None:
        page = f"/products/{product}"
        rows = sorted(self.known[product]["warehouses"], key=lambda w: -w["stock"])
        total = sum(w["stock"] for w in rows)
        text = f"{product} has no stock in any warehouse."
        if total:
            places = join(f"{w['stock']:,} in {w['warehouse_id']}" for w in rows)
            text = f"{product} has {units(total)} in stock: {places}."
        self._add("Confirmed", text, ("Stock records", page))
        for jump in self._rows("SELECT ratio FROM jumps WHERE product_id = ?", product):
            rise = round((jump["ratio"] - 1) * 20) * 5
            self._add("Confirmed", f"{product} orders rose about {rise}% in the last week.", ("Order records", page))
        waiting = self._rows("SELECT * FROM undelivered_orders WHERE product_id = ? AND expected_by IS NULL", product)
        if waiting:
            total = units(sum(r["ordered_units"] for r in waiting))
            self._add("Confirmed", f"{product} has {count(len(waiting), 'supplier order')} with no delivery date: "
                      f"{join(r['po_id'] for r in waiting)}, {total} in all.", ("Supplier orders", page))
        if self.order and self.order["product_id"] == product:
            self._add_first_sentence("Confirmed", self.order["source"])

    def _estimates(self, product: str) -> None:
        source = ("Forecast", f"/products/{product}")
        mine, top = self.known[product], self.risks["products"][0]
        if mine["short_units"] > 0:
            low, high = (round(sum(w[key] for w in mine["warehouses"])) for key in ("short_low", "short_high"))
            self._add("Estimate", f"{product} could be about {units(mine['short_units'])} short by {self.week_end}, likely "
                      f"{low:,} to {high:,}, if nothing arrives.", source)
            weekly = mine["short_by_supply"]["weekly"]
            most = all(mine["short_by_supply"][case] >= other["short_by_supply"][case]
                       for other in self.known.values() for case in mine["short_by_supply"])
            self._add("Estimate", f"If the usual weekly deliveries come, that falls to about {weekly:,.0f}."
                      + (f" {product} is the most short in all three delivery cases." if most else ""), source)
        elif self.order and self.order["product_id"] == product:
            self._add("Estimate", f"{product}: {self._cover()}", source)
        else:
            expected = units(sum(w["expected_orders"] for w in mine["warehouses"]))
            self._add("Estimate", f"{product} needs about {expected} by {self.week_end}, and every warehouse has enough.",
                      source)
        if mine is top and len(self.known) > 1 and (runner := self.risks["products"][1])["short_units"] > 0:
            name, orders = runner["product_id"], runner["short_by_supply"]["orders"]
            self._add("Estimate", f"{name} is next, at about {units(runner['short_units'])} short"
                      + (f", or {orders:,.0f} if its open orders arrive." if round(orders) < round(runner["short_units"]) else "."),
                      ("Forecast", f"/products/{name}"))
        for name, meaning in forecast.CASES.items():
            short = self._rows("SELECT * FROM case_results WHERE product_id = ? AND name = ? AND short_units > 0", product, name)
            if short:
                places = join(f"{r['warehouse_id']} would be about {units(r['short_units'])} short" for r in short)
                self._add("Estimate", f"If {product} {meaning[0].lower()}{meaning[1:]}, {places} by {self.week_end}.", source)

    def _supplier_messages(self, products: list[str]) -> None:
        found = [d for d in self.documents.values() if d["document_type"].startswith("Supplier")
                 and d["status"] == "Current" and self._about(d, products)]
        for d in sorted(found, key=lambda d: (d["effective_date"], d["document_id"]), reverse=True):
            self._quote("Suppliers say", d)
        for product in products:
            if not any(self._about(d, [product]) for d in found):
                self._add("Gaps and conflicts", f"None of the {len(self.documents)} documents has a current supplier "
                          f"message about {product}.")

    def _options(self, product: str) -> None:
        page = f"/products/{product}"
        if self.known[product]["short_units"] > 0:
            for r in self._rows("SELECT * FROM next_steps WHERE product_id = ? AND position = 1", product):
                self._add("Options", r["step"], ("Forecast", page), *_cited(r["sources"]))
        rows = self._rows("SELECT * FROM options WHERE product_id = ? ORDER BY position", product)
        for r in rows:
            if r["in_time"] == "no":
                continue
            text = f"{product}: {r['title']}"
            if r["units"] == 0:
                self._add("Options", f"{text}. Not possible.", ("Stock records", page), detail=r["check_first"])
                continue
            if r["units"]:
                text += f", {'up to ' if r['kind'] == 'transfer' else ''}{units(r['units'])}"
            when = "No date is known" if not r["arrives_by"] else (
                f"{'Arrives' if r['firm'] else 'Could arrive'} {dates(r['arrives_from'], r['arrives_by'])}")
            cost = f" Costs {r['extra_cost']}." if r["kind"] == "offer" else ""
            place = ("Stock records", page) if r["kind"] == "transfer" else ("Supplier orders", page)
            self._add("Options", f"{text}. {when}.{cost}", place, *_cited(r["sources"]),
                      detail=r["check_first"].replace(" No date is known.", ""))
        if not rows:
            self._add("Options", f"{product}: none needed this week.", ("Forecast", page))

    def _conflicts(self, product: str) -> None:
        gaps = "Gaps and conflicts"
        if self.order and self.order["product_id"] == product:
            assumed = f" We assume {day(self.order['due_by'])}." if self.order["due_by_is_assumed"] else ""
            self._add(gaps, f"The {product} order's quantity, warehouse and exact date are not given.{assumed}", self.order["source"])
        for r in self._rows("SELECT record, detail FROM data_issues WHERE code = 'receipt_run' AND record LIKE ?", f"{product} %"):
            self._add(gaps, f"{r['record']}: {r['detail']}. Count this stock before relying on it.",
                      ("Data checks", "/evidence"), "DOC-014")
        for (supplier, offered), offer in config.SUPPLIER_OFFERS.items():
            took = self._rows(
                "SELECT MIN(julianday(actual_delivery_date) - julianday(order_date)) AS low, "
                "MAX(julianday(actual_delivery_date) - julianday(order_date)) AS high FROM purchase_orders "
                "WHERE supplier_id = ? AND product_id = ? AND actual_delivery_date IS NOT NULL", supplier, product)[0]
            first, last = offer["days"]
            if offered == product and self._current(*offer["sources"]) and took["high"] and took["high"] > last:
                self._add(gaps, f"{supplier} says {first} to {last} days, but its past {product} orders took "
                          f"{took['low']:.0f} to {took['high']:.0f}.", ("Supplier orders", f"/products/{product}"), offer["sources"][-1])

    def _old_documents(self, products: list[str]) -> None:
        old = [d for d in self.documents.values() if d["status"] != "Current"
               and (d["product_or_supplier"] == "ALL" or self._about(d, products))]
        if old:
            self._add("Gaps and conflicts", f"Not used, because {'it is' if len(old) == 1 else 'they are'} out of date: "
                      f"{join(d['title'] for d in old)}.", *(d["document_id"] for d in old))

    @staticmethod
    def _about(document: dict, products: list[str]) -> bool:
        return any(p in document["product_or_supplier"] for p in products)

    def _current(self, *ids: str) -> bool:
        return all(self.documents.get(i, {}).get("status") == "Current" for i in ids)

    def _add_first_sentence(self, part: str, document_id: str) -> None:
        if self._current(document_id):
            self._add(part, self.documents[document_id]["document_text"].split(". ")[0].rstrip(".") + ".", document_id)

    def _quote(self, part: str, d: dict) -> None:
        self._add(part, f"{d['title']}, {day(d['effective_date'])}", d["document_id"], quote=d["document_text"])

    def _add(self, part: str, text: str, *sources: str | tuple[str, str], detail: str | None = None, quote: str | None = None):
        """A source is a document ID, or a (label, page) pair for our own records and results."""
        found = [{"label": s, "document_id": s, "href": None} if isinstance(s, str)
                 else {"label": s[0], "document_id": None, "href": s[1]} for s in sources
                 if not isinstance(s, str) or s in self.documents]
        self.parts[part].append({"text": text, "detail": detail, "quote": quote, "sources": found})

    def _rows(self, sql: str, *values) -> list[dict]:
        return [dict(row) for row in self.conn.execute(sql, values)]

    def _result(self, read_as: str | None, headline: str, second: str | None) -> dict:
        parts = [{"name": name, "meaning": PARTS[name], "facts": facts} for name, facts in self.parts.items() if facts]
        cited = dict.fromkeys(s["document_id"] for p in parts for f in p["facts"] for s in f["sources"] if s["document_id"])
        return {"read_as": read_as, "headline": headline, "second": second, "parts": parts,
                "documents": [self.documents[i] for i in cited]}


def _cited(sources: str) -> list[str]:
    return [s for s in sources.split(", ") if s]
