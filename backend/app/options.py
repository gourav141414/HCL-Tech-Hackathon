"""What a planner could do about each product, and how much of the priority order we can promise.

The app only lists options. A person approves every transfer, purchase and promise.
"""

import math
from dataclasses import dataclass

import pandas as pd

from app import config
from app.checks import receipt_runs
from app.ingest import Dataset
from app.text import count, day, join, units

URGENT = "An urgent transfer needs the logistics manager's approval."  # DOC-001
MIN_PAST_ORDERS = 5  # fewer than this says little about how long a supplier takes


@dataclass(frozen=True)
class Situation:
    """Everything the options depend on."""

    data: Dataset
    today: pd.Timestamp
    high: pd.DataFrame  # daily orders if demand is high, one column per product and warehouse
    short: pd.Series  # units short this week if nothing arrives, by product and warehouse
    undelivered: pd.DataFrame
    rules: dict[str, int]  # config.planning_rules()

    @property
    def stock(self) -> pd.Series:
        rows = self.data.demand[self.data.demand.Date == self.today]
        return rows.set_index(["Product_ID", "Warehouse_ID"]).Closing_Stock

    @property
    def current(self) -> set[str]:
        documents = self.data.documents
        return set(documents.loc[documents.Status == "Current", "Document_ID"])

    def day(self, ahead: int) -> pd.Timestamp:
        return self.today + pd.Timedelta(days=ahead)


def doubtful_stock(now: Situation) -> dict[tuple[str, str], int]:
    """Units recorded in an unusual run of receipts that supplier deliveries do not explain."""
    doubt: dict[tuple[str, str], int] = {}
    for run in receipt_runs(now.data.demand, now.data.orders):
        pair = (run.product, run.warehouse)
        doubt[pair] = doubt.get(pair, 0) + max(0, int(run.received - run.supplied))
    return {pair: min(units, int(now.stock[pair])) for pair, units in doubt.items()}


def spare(now: Situation, pair: tuple[str, str], days: int, doubtful: int = 0) -> int:
    """Units left after keeping enough for this many days of high orders."""
    return max(0, math.floor(now.stock[pair] - doubtful - now.high[pair].iloc[:days].sum() + 1e-6))


def build(now: Situation) -> dict[str, pd.DataFrame]:
    order = config.PRIORITY_ORDER
    priority = order["product_id"] if order["source"] in now.current else None
    doubt = doubtful_stock(now)
    options, steps = [], []
    for product, short in now.short.groupby(level=0):
        if short.sum() <= 0 and product != priority:
            continue
        due = pd.Timestamp(order["due_by"]) if product == priority else None
        found = _options(now, product, short.droplevel(0), doubt, due)
        options += [{"product_id": product, "position": i, **row} for i, row in enumerate(found, 1)]
        steps += [{"product_id": product, "position": i, "step": step, "sources": _cite(now, *sources)}
                  for i, (step, *sources) in enumerate(_next_steps(now, product, short.sum(), found, doubt, due), 1)]
    limits = _promise_limits(now, priority, doubt) if priority in now.stock.index.get_level_values(0) else []
    return {"options": pd.DataFrame(options), "next_steps": pd.DataFrame(steps), "promise_limits": pd.DataFrame(limits)}


def _options(now: Situation, product: str, short: pd.Series, doubt: dict, due: pd.Timestamp | None) -> list[dict]:
    found = [
        *_transfers(now, product, short, doubt),
        *_waiting(now, product),
        *_offers(now, product),
        *_new_order(now, product),
        *_chase(now, product),
    ]
    for row in found:
        row["in_time"] = _in_time(row, due)
    rank = {"yes": 0, "maybe": 1, None: 2, "no": 3}
    last = pd.Timestamp.max
    found.sort(key=lambda o: (rank[o["in_time"]] if due is not None else 0, o["arrives_by"] or last, o["units"] == 0))
    return found


def _option(now: Situation, kind: str, title: str, check: str, *sources: str, units=None, first=None, last=None,
            firm=False, cost="None", supplier=None, origin=None) -> dict:
    return {"kind": kind, "title": title, "units": units, "arrives_from": first, "arrives_by": last, "firm": int(firm),
            "extra_cost": cost, "check_first": check, "supplier_id": supplier, "origin": origin,
            "sources": _cite(now, *sources)}


def _transfers(now: Situation, product: str, short: pd.Series, doubt: dict) -> list[dict]:
    arrives = now.day(config.TRANSFER_DAYS)
    found = []
    for warehouse in short.index:
        pair = (product, warehouse)
        units = spare(now, pair, now.rules["TRANSFER_KEEPS_DAYS"])
        if units <= 0:
            continue
        notes, sources = [], [config.TRANSFER_SOURCE]
        if doubt.get(pair):
            notes.append(f"Count the stock. {doubt[pair]:,} of its {now.stock[pair]:,.0f} units are doubtful.")
        notes.append(URGENT)
        needs = [w for w in short.index if w != warehouse and (short[w] > 0 or short.sum() <= 0)]
        for place, source in config.WEEKDAY_ONLY.items():
            if place in needs and source in now.current and arrives.day_of_week >= 5:
                notes.append(f"It arrives on a {arrives:%A}, so {place} must agree first.")
                sources.append(source)
        sources += [config.STOCK_RULES[warehouse]] if warehouse in config.STOCK_RULES else []
        found.append(_option(now, "transfer", f"Move stock from {warehouse}", " ".join(notes), *sources, units=units,
                             first=arrives, last=arrives, firm=True, cost="Not given", origin=warehouse))
    if not found:
        found.append(_option(now, "transfer", "Move stock from another warehouse",
                             f"No warehouse has {product} to spare.", units=0))
    return found


def _waiting(now: Situation, product: str) -> list[dict]:
    mine = now.undelivered[(now.undelivered.product_id == product) & now.undelivered.expected_by.notna()]
    found = []
    for po in mine[mine.source.notna()].itertuples():
        found.append(_option(
            now, "wait", f"Wait for {po.supplier_id}, order {po.po_id}",
            f"It is for {po.warehouse_id}. The supplier has not given a firm date.", po.source, *config.NO_FIRM_DATE.get(
                (po.supplier_id, product), []), units=int(po.ordered_units), first=po.expected_from, last=po.expected_by,
            supplier=po.supplier_id))
    usual = mine[mine.source.isna()]
    if len(usual):
        found.append(_option(
            now, "wait", f"Wait for {count(len(usual), 'open order')}",
            f"{join(usual.po_id)}. Orders often arrive a little late and a little short.",
            units=int(usual.ordered_units.sum()), first=usual.expected_by.min(), last=usual.expected_by.max()))
    return found


def _offers(now: Situation, product: str) -> list[dict]:
    found = []
    for (supplier, offered), offer in config.SUPPLIER_OFFERS.items():
        if offered != product or not now.current.issuperset(offer["sources"]):
            continue
        extra = _track_record(now, product).cost.min() * offer["premium"]
        past = _track_record(now, product).query("Supplier_ID == @supplier")
        record = f" Its past {product} orders took {past.low.iloc[0]:.0f} to {past.high.iloc[0]:.0f} days." if len(past) else ""
        first, last = (now.day(d) for d in offer["days"])
        found.append(_option(
            now, "offer", f"Buy from {supplier}",
            f"Do not count on it until {supplier} accepts the order.{record} Procurement must approve it.",
            *offer["sources"], *config.PURCHASE_RULES, first=first, last=last,
            cost=f"INR {extra:,.2f} a unit, {offer['premium']:.0%} more", supplier=supplier))
    return found


def _new_order(now: Situation, product: str) -> list[dict]:
    """The quickest supplier at the normal price, judged by its past orders for this product."""
    record = _track_record(now, product)
    delayed = {s for (s, p), notice in config.SUPPLIER_DELAYS.items() if p == product and notice["source"] in now.current}
    usual = record[(record.cost <= record.cost.min()) & (record.orders >= MIN_PAST_ORDERS) & ~record.Supplier_ID.isin(delayed)]
    if usual.empty:
        return []
    best = usual.sort_values(["typical", "high", "Supplier_ID"]).iloc[0]
    return [_option(
        now, "order", f"Order from {best.Supplier_ID}",
        f"It has not offered this, so ask for a date. Its last {best.orders} {product} orders took "
        f"{best.low:.0f} to {best.high:.0f} days.",
        first=now.day(int(best.low)), last=now.day(int(best.high)), supplier=best.Supplier_ID)]


def _chase(now: Situation, product: str) -> list[dict]:
    mine = now.undelivered[(now.undelivered.product_id == product) & now.undelivered.expected_by.isna()]
    if mine.empty:
        return []
    return [_option(
        now, "chase", f"Chase {count(len(mine), 'late or unconfirmed order')}",
        f"{_orders(mine)}. No date is known.",
        units=int(mine.ordered_units.sum()))]


def _track_record(now: Situation, product: str) -> pd.DataFrame:
    """For each supplier of a product: its price and how many days its orders took to arrive."""
    done = now.data.orders[(now.data.orders.Product_ID == product) & now.data.orders.Actual_Delivery_Date.notna()]
    took = done.assign(days=(done.Actual_Delivery_Date - done.Order_Date).dt.days)
    return took.groupby("Supplier_ID").agg(
        orders=("days", "size"), low=("days", "min"), typical=("days", "median"), high=("days", "max"),
        cost=("Unit_Cost_INR", "median")).reset_index()


def _in_time(row: dict, due: pd.Timestamp | None) -> str | None:
    if due is None or row["arrives_by"] is None:
        return None
    if row["firm"] and row["arrives_by"] <= due:
        return "yes"
    return "maybe" if row["arrives_from"] <= due else "no"


def _next_steps(now: Situation, product: str, short: float, found: list[dict], doubt: dict, due) -> list[tuple]:
    by_kind: dict[str, list[dict]] = {}
    for row in found:
        by_kind.setdefault(row["kind"], []).append(row)
    moves = [o for o in by_kind["transfer"] if o["units"]]
    steps: list[tuple] = []
    if short > 0:
        by = now.day(config.SHORTAGE_DAYS)
        steps.append((f"Escalate the {product} shortage today: about {short:,.0f} units by {day(by)}.", "DOC-009"))
    for move in moves:
        if units := doubt.get((product, move["origin"])):
            steps.append((f"Count {product} at {move['origin']}. {units:,} units are doubtful.", "DOC-014"))
    if due is not None:
        steps.append(("Ask the account team for the priority order's quantity, warehouse and exact date.",
                      config.PRIORITY_ORDER["source"]))
    for move in moves:
        if due is not None and move["in_time"] == "yes":
            send_by = due - pd.Timedelta(days=config.TRANSFER_DAYS)
            steps.append((f"If a transfer from {move['origin']} is needed, send it by {day(send_by)}.",
                          config.TRANSFER_SOURCE))
        elif due is None:
            steps.append((f"Ask for approval to move stock from {move['origin']}. It takes {config.TRANSFER_DAYS} days.",
                          config.TRANSFER_SOURCE))
    late = now.undelivered[(now.undelivered.product_id == product) & now.undelivered.expected_by.isna()]
    if len(late):
        steps.append((f"Ask for a date for {_orders(late)}.",))
    if short > 0:
        steps += [(f"Ask {o['supplier_id']} how soon it can deliver a new order.",) for o in by_kind.get("order", [])]
    for offer in by_kind.get("offer", []):
        steps.append((f"Keep {offer['supplier_id']} as a backup. Promise nothing from it until it accepts an order.", "DOC-019"))
    return steps


def _promise_limits(now: Situation, product: str, doubt: dict) -> list[dict]:
    """For each warehouse and date: units we could promise, from its own stock and by transfer.

    "Sure" leaves out doubtful stock. A warehouse always keeps enough to last to the due date.
    """
    rows = []
    warehouses = list(now.stock[product].index)
    for warehouse in warehouses:
        others = [(product, w) for w in warehouses if w != warehouse]
        for ahead in range(1, config.FORECAST_DAYS + 1):
            keep = max(now.rules["PROMISE_KEEPS_DAYS"], ahead)
            pair = (product, warehouse)
            row = {"product_id": product, "warehouse_id": warehouse, "due_by": now.day(ahead),
                   "own_max": spare(now, pair, keep), "own_sure": spare(now, pair, keep, doubt.get(pair, 0)),
                   "transfer_max": 0, "transfer_sure": 0, "origins": "", "send_by": None, "weekend_source": None}
            if ahead >= config.TRANSFER_DAYS:
                keeps = now.rules["TRANSFER_KEEPS_DAYS"]
                row["transfer_max"] = sum(spare(now, p, keeps) for p in others)
                row["transfer_sure"] = sum(spare(now, p, keeps, doubt.get(p, 0)) for p in others)
                row["origins"] = join([w for p, w in others if spare(now, (p, w), keeps)])
                row["send_by"] = now.day(ahead - config.TRANSFER_DAYS)
                arrivals = [now.day(d) for d in range(config.TRANSFER_DAYS, ahead + 1)]
                if all(day.day_of_week >= 5 for day in arrivals):
                    row["weekend_source"] = _cite(now, config.WEEKDAY_ONLY.get(warehouse, "")) or None
            rows.append(row)
    return rows


def answer_promise(limit: dict, quantity: int) -> dict:
    """Can we promise this many units? Takes one row of promise_limits."""
    due, warehouse = day(pd.Timestamp(limit["due_by"])), limit["warehouse_id"]
    sure, most = limit["own_sure"] + limit["transfer_sure"], limit["own_max"] + limit["transfer_max"]
    from_own = min(quantity, limit["own_sure"] if quantity <= sure else limit["own_max"])
    move = min(quantity - from_own, limit["transfer_max"])
    notes = []
    if quantity <= limit["own_sure"]:
        status, answer = "yes", f"Yes. {warehouse} can supply {quantity:,} from its own stock."
    elif quantity <= sure:
        status, answer = "transfer", f"Yes, by moving {units(move)} from {limit['origins']}."
    elif quantity <= most:
        status, answer = "count", "Only if the doubtful stock is really there. Count it before promising."
        notes.append(f"Without the doubtful stock, we can promise {sure:,}.")
    elif most == 0:
        status, answer = "no", f"No. {warehouse} has none to spare by {due}."
        if not limit["send_by"]:
            notes.append(f"A transfer takes {config.TRANSFER_DAYS} days, so it would come too late.")
    else:
        status = "no"
        answer = f"Not in full by {due}. The most we could promise is {most:,}."
        if sure < most:
            notes.append(f"Without the doubtful stock, it is {sure:,}.")
        notes.append("The rest would need a supplier delivery, and none has a firm date.")
    if move:
        send = day(pd.Timestamp(limit["send_by"]))
        notes.append(f"Send {units(move)} from {limit['origins']} by {send}. {URGENT}")
        if limit["weekend_source"]:
            notes.append(f"They would arrive at a weekend, so {warehouse} must agree first ({limit['weekend_source']}).")
    return {"status": status, "answer": answer, "notes": notes, "from_own_stock": from_own, "by_transfer": move,
            "sure": sure, "most": most}


def _cite(now: Situation, *sources: str) -> str:
    """Only documents that are current may be used as evidence."""
    return ", ".join(sorted({s for s in sources if s in now.current}))


def _orders(undelivered: pd.DataFrame) -> str:
    return join(f"{po.po_id} ({po.supplier_id})" for po in undelivered.itertuples())
