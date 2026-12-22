import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { forgetAnswers } from "./api";
import { App } from "./App";
import { askAddress, MAIN_QUESTION } from "./AskPage";
import { addDays, day } from "./format";

function supply(stock: number, short_units: number, level: string, lasts_through: string | null, weekly: object = {}) {
  const days = level === "OK" ? null : stock / 10;
  const none = {
    short_units, level, lasts_through, days_of_stock: days, arrivals: [] as object[],
    bars: stock ? [{ start: 0, end: days ?? 14, sure: true }] : [],
  };
  return { none, orders: none, weekly: { ...none, ...weekly } };
}
const row = (warehouse_id: string, stock: number, short_units: number, level: string, lasts: string | null, weekly?: object) => ({
  supply: supply(stock, short_units, level, lasts, weekly),
  warehouse_id, stock, short_units, level, lasts_through: lasts,
  expected_orders: 70, expected_low: 60, expected_high: 80,
  short_low: Math.max(0, 60 - stock), short_high: Math.max(0, 80 - stock),
  days_of_stock: level === "OK" ? null : stock / 10,
});
const DELIVERED = { short_units: 25, arrivals: [{ date: "2026-10-01", units: 45 }], bars: [{ start: 2, end: 6.5, sure: false }] };
const P108 = [row("WH-WEST", 0, 70, "Critical", null, DELIVERED), row("WH-NORTH", 0, 70, "Critical", null)];
const P101 = [row("WH-WEST", 94, 0, "Watch", "2026-10-07"), row("WH-NORTH", 500, 0, "OK", null)];

const RISKS = {
  as_of: "2026-09-28", method: "Recent orders and day of the week", shortage_days: 7, forecast_days: 14,
  priority_order: { product_id: "P101", source: "DOC-012", due_by: "2026-10-04", due_by_is_assumed: true },
  supply_cases: [
    { id: "none", name: "Nothing arrives", meaning: "Counts only the stock we have today." },
    { id: "orders", name: "Open orders arrive", meaning: "Adds open orders." },
    { id: "weekly", name: "Weekly deliveries continue", meaning: "Adds the usual weekly delivery." },
  ],
  products: [
    { product_id: "P108", stock: 0, short_units: 140, short_value_inr: 14000, warehouses: P108, short_by_supply: { none: 140, orders: 140, weekly: 95 } },
    { product_id: "P104", stock: 30, short_units: 40, short_value_inr: 4000, warehouses: [row("WH-WEST", 30, 40, "High", "2026-10-01")],
      short_by_supply: { none: 40, orders: 40, weekly: 40 } },
    { product_id: "P101", stock: 594, short_units: 0, short_value_inr: 0, warehouses: P101, short_by_supply: { none: 0, orders: 0, weekly: 0 } },
  ],
};
const days = (from: string, count: number) => Array.from({ length: count }, (_, i) => addDays(from, i));
const history = days("2026-08-18", 42).map((date, i) => ({ date, orders: i === 40 ? null : 10 }));
const outlook = days("2026-09-29", 14).map((date) => ({ date, units: 10, low: 8, high: 14 }));
const forecast = (id: string, rows: object[], jump: number | null, growsUntil = "2026-10-04") => ({
  ...RISKS, product_id: id, jump_ratio: jump,
  brief_checks: id === "P101" ? [{ brief: "Orders rose 40%", data: "+45% over the last 14 days" }] : [],
  undelivered_orders: id === "P101" ? [
    { po_id: "PO1", supplier_id: "S201", warehouse_id: "WH-WEST", promised_date: "2026-09-21", ordered_units: 142,
      expected_from: "2026-09-29", expected_by: "2026-10-03", note: "Reported delay", source: "DOC-004" },
    { po_id: "PO2", supplier_id: "S204", warehouse_id: "WH-WEST", promised_date: "2026-08-10", ordered_units: 110,
      expected_from: null, expected_by: null, note: "Not counted", source: null },
  ] : [],
  case_meanings: jump ? { Fades: "Back to normal", Holds: "Stays", Grows: "Another 40%" } : {},
  warehouses: rows.map((r) => ({ ...r, history, forecast: outlook, cases: jump ? [
    { name: "Fades", expected_orders: 56, short_units: 0, days_of_stock: null, lasts_through: null, level: "OK" },
    { name: "Holds", expected_orders: 70, short_units: 0, days_of_stock: 9, lasts_through: "2026-10-07", level: "Watch" },
    { name: "Grows", expected_orders: 98, short_units: 18, days_of_stock: 6.7, lasts_through: growsUntil, level: "High" },
  ] : [] })),
});
const score = (name: string, error: number) => ({ name, error, bias: -0.012, chosen: name === "Ours", weeks: [error] });
const ANSWERS: Record<string, unknown> = {
  "/api/risks": RISKS,
  "/api/forecasts/P108": forecast("P108", P108, null),
  "/api/forecasts/P101": forecast("P101", P101, 1.71),
  "/api/evaluation": {
    weeks: ["2026-08-18", "2026-09-22"], range_share: 0.8, range: { inside: 140, checked: 180 },
    weekly_deliveries: { right: 175, checked: 180, size_error: 0.17 },
    assumptions: [{ text: "Each warehouse keeps at least 7 days.", setting: "PROMISE_KEEPS_DAYS" }, { text: "Due by 4 Oct.", setting: null }],
    methods: [score("Ours", 0.116), score("Poisson regression (ML)", 0.121)],
    jumped: [{ product_id: "P101", ratio: 1.71, range: { inside: 0, checked: 3 }, methods: [
      { name: "Poisson regression (ML)", error: 0.214, bias: 0, last_week_error: 0.335 },
      { name: "Ours", error: 0.225, bias: -0.094, last_week_error: 0.382 }] }],
  },
  "/api/data-issues": { issues: [{ code: "missing_orders", title: "Customer orders missing", action: "Kept as missing.",
    count: 1, records: [{ record: "P101 WH-SOUTH, 26 Sep", detail: "40 units were sold that day" }] }] },
};

const choice = (title: string, more: object = {}) => ({
  kind: "wait", title, units: null, arrives_from: null, arrives_by: null, firm: 0, in_time: null,
  extra_cost: "None", check_first: `Check ${title}`, sources: "", ...more,
});
const noOptions = (id: string) => ({
  product_id: id, options: [], next_steps: [], promise_limits: [], keeps_days: { own: 7, transfer: 14 } });
ANSWERS["/api/options/P108"] = {
  ...noOptions("P108"),
  options: [choice("Order from S205", { arrives_from: "2026-10-03", arrives_by: "2026-10-08" }), choice("Move stock", { units: 0 })],
  next_steps: [{ step: "Escalate the P108 shortage today.", sources: "DOC-009" }],
};
ANSWERS["/api/options/P101"] = {
  ...noOptions("P101"),
  options: [
    choice("Move stock from WH-NORTH", { kind: "transfer", units: 1254, firm: 1, in_time: "yes", arrives_from: "2026-10-03", arrives_by: "2026-10-03", sources: "DOC-001" }),
    choice("Buy from S206", { kind: "offer", in_time: "maybe", arrives_from: "2026-10-02", arrives_by: "2026-10-07" }),
    choice("Wait for S201", { in_time: "no", arrives_from: "2026-10-09", arrives_by: "2026-10-13" }),
  ],
  promise_limits: [{ warehouse_id: "WH-WEST", own_sure: 0, own_max: 0, transfer_sure: 440, transfer_max: 1254 }],
};
const askPath = (question: string) => `/api/ask?question=${encodeURIComponent(question)}`;
const page = (label: string, href: string) => ({ label, href, document_id: null });
const cite = (id: string) => ({ label: id, href: null, document_id: id });
const paper = (id: string, title: string, status = "Current") => ({
  document_id: id, title, status, document_type: "Supplier Notice", effective_date: "2026-09-25",
  product_or_supplier: "P101 / S201", document_text: `Full text of ${id}.` });
ANSWERS[askPath(MAIN_QUESTION)] = {
  read_as: "Which product is most at risk, and what can we do?",
  headline: "P108 is most at risk: about 140 units short by 5 Oct.", second: "P101 has the customer deadline.",
  parts: [
    { name: "Confirmed", meaning: "From records", facts: [
      { text: "P108 has no stock in any warehouse.", detail: null, quote: null, sources: [page("Stock records", "/products/P108")] }] },
    { name: "Suppliers say", meaning: "In their own words", facts: [
      { text: "S201 delay notice, 25 Sep", detail: null, quote: "Shipments may be delayed.", sources: [cite("DOC-004")] }] },
    { name: "Gaps and conflicts", meaning: "What is missing", facts: [
      { text: "Not used, because it is out of date.", detail: null, quote: null, sources: [cite("DOC-013")] }] },
  ],
  documents: [paper("DOC-004", "S201 delay notice"), paper("DOC-013", "Old transfer policy", "Superseded")],
};
ANSWERS[askPath("Tell me a joke")] = {
  read_as: null, headline: "We cannot answer that question.", second: "This page covers shortages.", parts: [], documents: [] };
const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const serve = (changes: Record<string, unknown> = {}) => {
  const fake = vi.fn(async (path: string) => reply({ ...ANSWERS, ...changes }[path]));
  vi.stubGlobal("fetch", fake);
  return fake;
};
const open = (path: string) => { window.history.replaceState(null, "", path); render(<App />); };
const heading = async (text: RegExp | string) => screen.findByRole("heading", { level: 1, name: text });

beforeEach(() => { forgetAnswers(); vi.stubGlobal("scrollTo", vi.fn()); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

test("overview: loading, then the biggest shortage and the priority order", async () => {
  serve();
  open("/");
  expect(screen.getByRole("status").textContent).toContain("Loading");
  await heading("P108 is out of stock in both warehouses.");
  screen.getByText("P101 can cover the next 7 days, but a priority order is due by 4 Oct (our assumption).");
  screen.getByText("Stock as of 28 September 2026");
});

test("overview: critical and priority products first, all on request", async () => {
  serve();
  open("/");
  const table = await screen.findByRole("table");
  const names = () => within(table).getAllByText(/^P\d{3}$/).map((n) => n.textContent);
  expect(names()).toEqual(["P108", "P101"]);
  fireEvent.click(screen.getByLabelText("All 3 products"));
  expect(names()).toEqual(["P108", "P104", "P101"]);
  expect(within(table).getAllByText("Out now")).toHaveLength(2);
  within(table).getByText("Over 14 days");
});

test("overview: says when the top two are too close to call", async () => {
  serve();
  open("/");
  await screen.findByRole("table");
  expect(screen.queryByText(/are close/)).toBeNull(); // 140 against 40
  cleanup();
  forgetAnswers();
  const [p108, p104, p101] = RISKS.products;
  const near = { ...p104, short_units: 135, short_value_inr: 15000, short_by_supply: { none: 135, orders: 60, weekly: 40 } };
  serve({ "/api/risks": { ...RISKS, products: [p108, near, p101] } });
  open("/");
  await screen.findByText("P108 and P104 are close: about 140 and 135 units short. By value P104 is ahead, at INR 15k "
    + "against INR 14k. P108 is clearly worse only once open orders are counted: 140 against 60 units.");
});

test("runway: bars match the results, and have words for screen readers", async () => {
  serve();
  open("/");
  const rows = within(await screen.findByRole("table")).getAllByRole("row");
  const bar = (name: string, at: number) =>
    rows.filter((r) => r.textContent!.includes(name))[at]!.querySelectorAll<HTMLElement>("[data-bar]");
  expect(bar("WH-WEST", 0)).toHaveLength(0); // P108 has no stock
  const p101 = bar("WH-WEST", 1);
  expect([p101[0]!.dataset.bar, p101[0]!.style.left]).toEqual(["sure", "0%"]);
  expect(parseFloat(p101[0]!.style.width)).toBeCloseTo((9.4 / 14) * 100);
  expect(screen.getAllByText("Out of stock now")).toHaveLength(2);
  screen.getByText("Stock lasts: 7 Oct");
  screen.getByText("P101 order due 4 Oct, assumed");
});

test("overview: shows what deliveries change without reordering products", async () => {
  serve();
  open("/");
  const table = await screen.findByRole("table");
  expect(screen.queryByText("Delivery expected")).toBeNull();
  fireEvent.click(screen.getByLabelText("Weekly deliveries continue"));
  screen.getByText("Adds the usual weekly delivery. P108 is still the most short, by about 95 units.");
  within(table).getByText("95 short");
  within(table).getByText("Out of stock now. Deliveries expected: 45 on 1 Oct");
  screen.getByText("Delivery expected");
  expect(within(table).getAllByText(/^P\d{3}$/).map((n) => n.textContent)).toEqual(["P108", "P101"]);
});

test("product: compares supply cases and explains each supplier order", async () => {
  serve();
  open("/products/P108");
  await screen.findByRole("heading", { name: "If deliveries arrive" });
  screen.getByText("45 arriving 1 Oct");
  screen.getByText("95 short");
  screen.getByText("There are none for P108.");
  cleanup();
  open("/products/P101");
  await screen.findByText("29 Sep to 3 Oct");
  screen.getByText("Reported delay (DOC-004)");
  screen.getByText("No date");
});

test("options: arrival bars sit on their dates, and firm differs from likely", async () => {
  serve();
  open("/products/P101");
  const row = (await screen.findByText("Move stock from WH-NORTH")).closest("tr")!;
  const bar = row.querySelector<HTMLElement>("[data-arrival]")!;
  expect(bar.dataset.arrival).toBe("firm");
  expect(parseFloat(bar.style.left)).toBeCloseTo((4 / 14) * 100); // 3 Oct is the 5th day
  expect(parseFloat(bar.style.width)).toBeCloseTo(100 / 14);
  within(row).getByText("Yes");
  within(row).getByText("Up to 1,254");
  const late = screen.getByText("Wait for S201").closest("tr")!.querySelector<HTMLElement>("[data-arrival]")!;
  expect(parseFloat(late.style.left) + parseFloat(late.style.width)).toBeCloseTo(100); // cut at the last day shown
  within(screen.getByText("Buy from S206").closest("tr")!).getByText("Not certain");
});

test("options: a short product gets an escalation note, and no promise calculator", async () => {
  serve();
  open("/products/P108");
  await screen.findByText("Escalate the P108 shortage today.");
  screen.getByText("WH-WEST (70 short), WH-NORTH (70 short)");
  screen.getByText("About 140 units by 5 Oct, likely 120 to 160");
  screen.getByText(/it is about 95\./);
  screen.getByText("Not possible");
  expect(screen.queryByText("How much can we promise?")).toBeNull();
});

test("promise calculator: asks the server only when checked, and shows the answer", async () => {
  const asked = "/api/promise/P101?quantity=300&warehouse=WH-WEST&due=2026-10-04";
  const fetched = serve({ [asked]: { status: "transfer", answer: "Yes, by moving 300 units.", notes: ["Send by 29 Sep."] } });
  open("/products/P101");
  await screen.findByRole("heading", { name: "How much can we promise?" });
  expect(fetched.mock.calls.some(([path]) => path.startsWith("/api/promise"))).toBe(false);
  fireEvent.submit(screen.getByRole("button", { name: "Check" }).closest("form")!);
  await screen.findByText("Yes, by moving 300 units.");
  screen.getByText("Send by 29 Sep.");
});

test("promise calculator: explains a rejected request", async () => {
  const fake = vi.fn(async (path: string) =>
    path.startsWith("/api/promise") ? reply({ detail: "Choose a date from 2026-09-29 to 2026-10-12." }, 422) : reply(ANSWERS[path]));
  vi.stubGlobal("fetch", fake);
  open("/products/P101");
  fireEvent.submit((await screen.findByRole("button", { name: "Check" })).closest("form")!);
  await screen.findByText("Choose a date from 2026-09-29 to 2026-10-12.");
});

test("ask: starts with questions that work, and sends nothing until asked", async () => {
  const fetched = serve();
  open("/ask");
  await heading("Ask about shortages or the P101 customer order");
  expect(fetched.mock.calls.some(([path]) => path.startsWith("/api/ask"))).toBe(false);
  fireEvent.click(screen.getByRole("link", { name: MAIN_QUESTION }));
  await heading(/P108 is most at risk/);
  screen.getByText("We read this as: Which product is most at risk, and what can we do?");
  expect(screen.getByRole("link", { name: "Stock records" }).getAttribute("href")).toBe("/products/P108");
});

test("ask: selecting a source opens that document below its fact", async () => {
  serve();
  open(askAddress(MAIN_QUESTION));
  const source = await screen.findByRole("button", { name: "Read DOC-004" });
  expect(screen.queryByText("Full text of DOC-004.")).toBeNull();
  fireEvent.click(source);
  screen.getByText("Full text of DOC-004.");
  expect(source.getAttribute("aria-expanded")).toBe("true");
  expect(source.closest("li")!.textContent).toContain("Full text of DOC-004.");
  fireEvent.click(screen.getByRole("button", { name: "Read DOC-013" }));
  screen.getByText("Out of date. Not used as evidence.");
  fireEvent.click(source);
  expect(screen.queryByText("Full text of DOC-004.")).toBeNull(); // selecting it again closes it
  await heading(/P108 is most at risk/); // the answer stays
});

test("ask: Enter asks a typed question, a question we cannot answer offers ones we can, and Back works", async () => {
  serve();
  open(askAddress(MAIN_QUESTION));
  await heading(/P108 is most at risk/);
  const box = screen.getByLabelText<HTMLTextAreaElement>("Your question");
  expect(box.value).toBe(MAIN_QUESTION);
  fireEvent.change(box, { target: { value: "  Tell me a joke " } });
  fireEvent.keyDown(box, { key: "Enter" });
  await heading("We cannot answer that question.");
  expect(window.location.search).toBe("?q=Tell%20me%20a%20joke");
  screen.getByRole("link", { name: "How much P101 can we promise the customer?" });
  expect(screen.queryByRole("button", { name: /^Read DOC/ })).toBeNull();
  window.history.back();
  await heading(/P108 is most at risk/);
});

test("ask: shows why a question was rejected", async () => {
  vi.stubGlobal("fetch", vi.fn(async (path: string) =>
    path.startsWith("/api/ask") ? reply({ detail: "Type a question first." }, 422) : reply(ANSWERS[path])));
  open("/ask?q=ab");
  await screen.findByText("Type a question first.");
});

test("the demo path runs without dead ends, and Back works", async () => {
  const fetched = serve();
  open("/");
  fireEvent.click(await screen.findByRole("link", { name: "P108" }));
  await heading("P108 could be about 140 units short in the next 7 days.");
  expect(document.title).toBe("P108 | Supply risk");
  fireEvent.click(screen.getByRole("link", { name: "Compare with P101" }));
  await heading("P101 orders jumped about 70% in the last week.");
  fireEvent.click(screen.getByRole("link", { name: "Ask about the whole situation" }));
  await heading("P108 is most at risk: about 140 units short by 5 Oct.");
  expect(document.title).toBe("Ask | Supply risk");
  fireEvent.click(screen.getByRole("link", { name: "See how accurate this forecast is" }));
  await heading("On past weeks, our forecast was off by about 12%.");
  expect(window.location.pathname).toBe("/evidence");
  fireEvent.click(screen.getByRole("link", { name: "Risk overview" }));
  await heading("P108 is out of stock in both warehouses.");
  expect(fetched.mock.calls.filter(([path]) => path === "/api/risks")).toHaveLength(1);
});

test("product: shows ranges when orders are steady", async () => {
  serve();
  open("/products/P108");
  await heading(/P108/);
  expect(screen.getAllByText("60 to 80").length).toBeGreaterThan(0);
  expect(screen.queryByText("Fades")).toBeNull();
});

test("product: shows three cases after a jump, and says what they leave out", async () => {
  serve();
  open("/products/P101");
  await heading(/P101 orders jumped/);
  screen.getByText("Every warehouse lasts to the assumed deadline of 4 Oct in all three cases, before counting the priority order.");
  screen.getByText(/priority order is not included, because its size is not given/);
  within(screen.getByText("Orders rose 40%").closest("tr")!).getByText("+45% over the last 14 days");
  expect(screen.getAllByText("18 short this week")).toHaveLength(2);
});

test("product: warns when a case fails before the deadline", async () => {
  serve({ "/api/forecasts/P101": forecast("P101", P101, 1.71, "2026-10-02") });
  open("/products/P101");
  await screen.findByText(/would run out before the assumed deadline of 4 Oct if it grows, before counting the priority order/);
});

test("chart can be read with the keyboard, including gaps", async () => {
  serve();
  open("/products/P108");
  const chart = (await screen.findAllByRole("img"))[0]!;
  fireEvent.keyDown(chart, { key: "ArrowLeft" });
  screen.getByText("27 Sep: record missing");
  fireEvent.keyDown(chart, { key: "ArrowRight" });
  screen.getByText("28 Sep: 10 orders");
  fireEvent.keyDown(chart, { key: "ArrowRight" });
  screen.getByText("29 Sep: about 10, likely 8 to 14");
});

test("evidence: reports weak spots as well as strengths, and data problems", async () => {
  serve();
  open("/evidence");
  await heading(/off by about 12%/);
  screen.getByText(/lowest error of the 2 methods, but only just/);
  screen.getByText(/It held 78% \(140 of 180\)/);
  screen.getByText(/our error was 38%, and none of its 3 warehouses landed in the likely range/);
  screen.getByText("P101 WH-SOUTH, 26 Sep");
  screen.getByText("Its forecasts ran about 1% too low overall, and 9% too low for P101.");
  screen.getByText(/Promotions are not used in the forecast/);
  screen.getByText(/on the day we expected in 175 of 180 past checks/);
  expect(screen.getAllByText("Can be changed in the settings file.")).toHaveLength(1);
  screen.getByText("Due by 4 Oct.");
});

test("evidence: says so when another method ties", async () => {
  const result = ANSWERS["/api/evaluation"] as object;
  serve({ "/api/evaluation": { ...result, methods: [score("Poisson regression (ML)", 0.1159), score("Ours", 0.1161)] } });
  open("/evidence");
  await screen.findByText("It tied with Poisson regression (ML), at 11.6%. We kept ours because it is simpler and easier to explain.");
});

test("explains a failure and recovers on retry", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => reply({ detail: "No results yet. Run `make data`, then reload." }, 503)));
  open("/");
  expect((await screen.findByRole("alert")).textContent).toContain("make data");
  serve();
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  await screen.findByRole("table");
});

test("handles no server, no results and wrong addresses", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("offline"); }));
  open("/");
  expect((await screen.findByRole("alert")).textContent).toContain("not responding");
  cleanup();
  serve({ "/api/risks": { ...RISKS, products: [] } });
  open("/");
  await heading("No products to show");
  cleanup();
  forgetAnswers();
  serve();
  open("/products/P999");
  await heading("There is no product called P999");
  cleanup();
  open("/nowhere");
  await heading("There is no page at this address");
});

test("dates do not shift", () => {
  expect(day("2026-09-28", "long")).toBe("28 September 2026");
  expect(day(addDays("2026-09-28", 7))).toBe("5 Oct");
});
