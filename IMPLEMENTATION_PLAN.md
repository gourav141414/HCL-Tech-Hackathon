# Implementation Plan: Supply Chain Demand & Shortage Intelligence

Status: **all 6 stages built.** See [HANDOFF.md](HANDOFF.md) for progress. Main story, database and LLM use were agreed with the user on 2026-12-22. See [ARCHITECTURE.md](ARCHITECTURE.md) for the simple explanation. Planning date ("today") is **Mon 2026-09-28**, the last day in the data.

Sources: the challenge brief (PDF, sections 1-8) and the dataset workbook (3 sheets). The forecast results in section 4.1 and the shortages in section 4.2 come from the tested pipeline. Other figures are from the first analysis and may differ by a few units.

## 1. Problem we will solve

> For each product and warehouse, will stock cover the next 7 days, how sure are we, and what can the planner do before the P101 customer deadline?

A planner gets a ranked shortage list, a situation page for P101 and P108, and a cited answer to the brief's business question. The system advises only. It never orders, transfers or promises anything (DOC-017).

### Central finding

The brief's story is about P101, but **P101 is not the product most at risk next week.**

| | P101 (the story) | P108 (the data) |
|---|---|---|
| Stock on 28 Sep | 2,695 units | 0 in all three warehouses |
| 7-day gap, no further receipts | 0 | about 865 units |
| Main exposure | WH-WEST runs out in about 9 days, WH-SOUTH in about 12, if the surge holds | Already losing orders |
| Supplier messages | Delay notice, no confirmed recovery date | **None supplied: a gap to report** |

P109 (833), P107 (730) and P110 (710) are close behind. P109 falls to about 458 if its open POs due in 7 days arrive in full. The answer must therefore cover both: the largest projected shortage, and P101 as the named customer commitment.

## 2. What the data says

| Sheet | Contents |
|---|---|
| Demand_Inventory | 2,700 rows: 10 products x 3 warehouses x 90 days (1 Jul-28 Sep 2026) |
| Supplier_Deliveries | 540 POs, 6 suppliers; 18 Open, 11 Unconfirmed |
| Operational_Documents | 20 documents; 2 are Superseded (DOC-005, DOC-013) |

### Data issues and how we treat them

| Issue | Treatment |
|---|---|
| 37 missing `Customer_Orders` | Keep missing and flag. Never convert to 0. Exclude from scoring |
| 283 stockout rows; sales trail orders by 8,688 units | Forecast `Customer_Orders`, not `Units_Sold` (DOC-010) |
| 22 missing `Units_Received`; two imply receipts of 217 and 240 units | Show the implied value and flag it. Do not silently correct it (DOC-014) |
| PO deliveries and ledger receipts do not reconcile: no same-day quantity match; 68,582 vs 74,973 units in total | Ledger closing stock is the stock position. POs inform future supply only. Never add delivered POs to stock |
| PO10381: 89 units marked delivered to WH-WEST on 28 Sep, but no ledger receipt that day | Flag for physical check |
| P101 WH-NORTH gained at least 90 units a day for 8 days (21-28 Sep) without matching POs | Verify the "spare" stock before relying on a transfer |

### Brief vs data

| Brief says | Data shows | Treatment |
|---|---|---|
| Orders up 40% | About +40% to +50% by warehouse (last 14 days vs prior 28); about +70% (last 7 vs prior 28) | Show both windows |
| S201 supplies 35% of components | 22.6% of P101 ordered units overall; 32.1% for orders since 30 Aug | Show as a contradiction; use PO data for calculations |
| Alternative costs 25% more | S206 at INR 537.50 vs 430.00 | Confirmed |
| Order due within 7 days | DOC-012 gives **no quantity, warehouse or exact date** | Report how much can be promised; ask for the missing facts |

## 3. Options for the planner

### P101, before the customer deadline

DOC-012 is dated 27 Sep, so we read the deadline as no later than **Sun 4 Oct** (assumption).

| Option | Timing | Evidence and catch |
|---|---|---|
| Serve from local stock | Now | After 7 days of surge-level demand, spare is about 100 units at WH-WEST and 181 at WH-SOUTH |
| Transfer from WH-NORTH | 5 calendar days: about Sat 3 Oct | Holds 1,888 units. Verify stock and keep a local buffer (DOC-001, 007). Weekend arrival at WH-SOUTH needs coordination (DOC-008) |
| Wait for S201 | PO10471 (142 units): 29 Sep-3 Oct. PO10271 (102 units): 9-13 Oct | Promised date plus the provisional 8-12 day delay (DOC-004). No firm date (DOC-011) |
| Buy from S206 | 4-9 days after PO acceptance | INR 107.50 more per unit. Not safe for the deadline (DOC-019). Past P101 lead time was 7-13 days. Needs approval (DOC-003, 017) |

Likely recommendation: verify WH-NORTH stock and the order quantity today, prepare a transfer, and hold S206 as a contingency. DOC-013's two-day transfer is superseded and must never be used.

### P108, the largest shortage

- **Transfer:** not possible. All three warehouses are at zero.
- **Chase existing orders:** only two are outstanding, both from S204 and Unconfirmed: PO10408 (110 units, WH-WEST, promised 10 Aug) and PO10028 (86 units, WH-NORTH, promised 8 Sep). Even if both arrive, most of the gap remains.
- **New order:** any supplier needs a confirmed quantity and date first. No supplier communication about P108 was supplied.
- **Escalate now** with product, location, quantity and caveats, in the format DOC-009 sets out.

## 4. Method

### 4.1 Demand forecast
Forecast daily orders for 7 days for each of the 30 product/warehouse pairs, then total them. Also run 14 days for P101, because its supplier delay reaches past day 7.

Backtest: the last 6 separate 7-day weeks, training only on earlier days. WAPE is total absolute error divided by total demand; lower is better.

| Model | WAPE, all | WAPE, P101 |
|---|---|---|
| Smoothing x weekday | **11.6%** | 22.5% |
| Poisson regression | **11.6%** | **21.9%** |
| Gradient boosting | 11.8% | **21.9%** |
| 7-day average | 13.7% | 22.8% |
| Same day last week | 14.8% | 26.3% |

- **Default: smoothing x weekday.** The best ML model ties, so we kept the simpler, explainable one. Both ML models learn from recent orders compared with each warehouse's own average.
- **Every model under-forecasts P101** (bias about -9%), because the surge starts in the final week. In that week alone, P101 error was 36% to 38%.
- **Jump rule:** a product has jumped when its last 7 days average at least 1.3 times the 28 days before. On this data it fires only for P101, from 25 Sep. The forecast then uses the last 7 days' level.
- **P101 cases (user decision):** fades = back to normal over 7 days; holds = last week's level; grows = another 40%, repeating the rise in the brief. No week has passed since the jump, so the cases cannot be tested.
- Ranges hold the middle 80% of past results. Checked one week against the others, they held 78% (140 of 180), but none of P101's three warehouses in the jump week.
- Promotions: P101 is flagged as promoted on 27-28 Sep, no future calendar is supplied, and there is no overall uplift in the data. Not used as a driver; stated as a limitation.

### 4.2 Shortage risk
`gap = max(0, forecast demand - closing stock - counted supply)`, calculated day by day so late arrivals do not hide an earlier stockout.

| Supply case | What counts |
|---|---|
| Nothing arrives (used for ranking) | Stock on hand only |
| Open orders arrive | Plus Open POs: promised date plus the supplier's average delay rounded up (2 days for all six), times its average fill rate (about 95%) |
| Weekly deliveries continue | Stock plus the usual weekly ledger receipt: same weekday, average of the last four. Sensitivity check only |

The last two are never added together, to avoid double counting. Unconfirmed POs never count. Open POs promised by today are shown but do not count without a new date, except S201 P101 orders, which use the longest delay in DOC-004 (12 days) while that notice is current.

| 7-day shortage | P108 | P109 | P107 | P110 |
|---|---|---|---|---|
| Nothing arrives | 867 | 838 | 739 | 686 |
| Open orders arrive | 867 | 525 | 739 | 686 |
| Weekly deliveries continue | 305 | 246 | 178 | 193 |

Check on six past weeks: the weekly delivery came on the expected day in 175 of 180 cases, and its size was off by 17%. P101 at WH-SOUTH did not get its usual delivery on 23 Sep.

Risk levels: **Critical** = runs out within 2 days; **High** = within 7; **Watch** = within 14; **OK** = later. Thresholds were agreed with the user; the brief does not set them. Rank by gap units, then by value.

### 4.3 Planner answer
A fixed pipeline, not an open-ended chatbot:

1. Match the question to one of two supported types with key phrases: risk and options (for any product), or P101 commitment (with optional quantity, warehouse and date). Otherwise say it is unsupported and show the closest documents.
2. Pull numbers from the stored forecast and risk run.
3. Add every current supplier message about the product, quoted in full, newest first. Superseded documents appear only as "not used". TF-IDF search is used only for unsupported questions, because ranking could hide an important notice.
4. Build the answer in labelled parts: **Confirmed**, **Estimate**, **Suppliers say**, **Options**, **Gaps and conflicts**. Every fact links to a document or to the page that shows the records.

Why this approach: with 20 short documents, vector databases and agents add risk without benefit, and the answer stays repeatable and testable. An LLM may later reword the finished answer. It stays off by default, must not change numbers or citations, and needs confirmation that external AI services are allowed.

## 5. Architecture

**React + Tailwind**, **FastAPI** and **SQLite**, run locally without Docker (user decision, replacing the procedure's PostgreSQL default). The data is small and has one user, and this leaves less to fail in a live demo. No Redis, message queue or separate ML service.

```
Workbook -> import and checks -> SQLite -> forecast -> risk -> answer -> API -> UI
```

```
backend/app/{ingest,forecast,risk,knowledge,api}/   backend/tests/
frontend/src/        data/ (supplied files, unmodified)        docs/
.env.example   Makefile
```

**Tables:** `demand_inventory`, `purchase_orders`, `documents`, `data_issues`, `analysis_runs`, `forecasts`, `risk_results`, `backtest_results`.

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | Health check |
| `GET /api/risks` | Ranked risks with filters, plus shortages, deliveries and runway bars in each supply case |
| `GET /api/forecasts/{product}` | History, forecast, range and cases for each warehouse; undelivered supplier orders |
| `GET /api/options/{product}` | Options, next steps and promise limits. Empty for products with no shortage or priority order |
| `GET /api/promise/{product}` | Can we promise this quantity, from this warehouse, by this date? Priority-order product only |
| `GET /api/ask?question=` | Cited answer. GET, because it only reads, and each answer then has its own address |
| `GET /api/evaluation`, `GET /api/data-issues` | Quality evidence |

**Screens:** (1) Risk overview, (2) Product situation (P101 and P108), (3) Ask, (4) Evidence: model results and data issues.

### UI and demo flow

Full design: [DESIGN.md](DESIGN.md). In short:

- **Main visual:** a 14-day stock runway showing what runs out before help arrives.
- **Demo path:** overview -> P108 -> P101 -> Ask -> Evidence. Each screen answers one question and leads to the next.
- **Look:** neutral background, one main colour, red and amber only for risk, Barlow font. Solid means we are sure, hatched means estimated or not confirmed.
- **Smooth in a live demo:** results calculated beforehand, no layout jumps, selected product kept across screens, fonts stored in the app.
- **Avoid a generic look:** no card grids, gradients, emojis or decorative motion. Follow the `frontend-design` skill while building, then review screenshots.

**No login in the core build.** The brief has no user roles and the app takes no business actions. This departs from the procedure's auth default. If we add decision recording, backend-enforced planner and approver roles come with it.

## 6. Build order

Build in stages, not all at once: **stage 1** = tasks 1-2, **stage 2** = task 3, **stage 3** = task 4, **stage 4** = task 5, **stage 5** = task 6, **stage 6** = tasks 7-9. Stop after each stage for the user to review. Ask the user before any decision that affects the idea.

| # | Task | Needs | Size | Done when |
|---|---|---|---|---|
| 1 | Project setup, database, import, data checks | - | M | Row counts are 2,700 / 540 / 20; known issues are listed; re-import adds no duplicates |
| 2 | **First full flow:** simple forecast -> risk -> API -> risk table | 1 | M | Browser shows the ranked list from the database, using the DESIGN.md colours, font and page layout |
| 3 | Backtest, chosen model, ranges, surge cases | 2 | M | Results reproduce with one command; no future data in training |
| 4 | Day-by-day risk with three supply cases, shown on the stock runway | 2 | M | Hand-calculated examples pass; runway dates match the API |
| 5 | P101 and P108 options, promise calculator | 4 | M | Dates and quantities match section 3 |
| 6 | Document search and cited answers | 4, 5 | M | Business question answered; superseded documents not used as evidence |
| 7 | Finish four screens, demo flow and all UI states | 3-6 | M | Loading, empty, error and success states work; the DESIGN.md demo path runs without dead ends; screenshots, design and accessibility reviewed |
| 8 | Full tests, clean start, demo reset | 7 | S | One command each; run from a fresh start |
| 9 | README, HLD, API notes, demo script | 8 | S | All four brief deliverables covered |

### Six-hour checkpoints

| By | Must be working | If late |
|---|---|---|
| 1:15 | Tasks 1-2 | Keep the table; finish styling in task 7 |
| 2:45 | Tasks 3-4 | Keep the default model; drop the ML challengers from the UI |
| 4:00 | Tasks 5-6 | Support only the main business question |
| 5:00 | Tasks 7-8, then **feature freeze** | Merge Evidence into the overview |
| 5:30 | Task 9 and one full rehearsal | - |
| 6:00 | Demo | - |

**Only if ahead:** LLM rewording, decision recording with roles, CSV export.

## 7. Requirements and tests

| Brief outcome | Tasks | Check |
|---|---|---|
| Demand insight | 3 | Backtest vs baselines; leakage test |
| Shortage visibility | 4 | Unit tests: zero stock, exact cover, late PO, unconfirmed PO |
| Actionable interpretation | 5, 6 | P101 and P108 options: dates, quantities, costs and approvals |
| Evidence of quality | 3, 8 | WAPE, bias, range coverage, weak spots shown |
| Trustworthy answer | 6 | 88 test questions for reading, 22 for document search; valid citations; numbers match the database |
| Limitations stated | 6, 9 | Shown in the app and README |

Also tested: malformed files, unknown products (404), invalid input (422), empty results, repeated import, missing database file, and UI -> API -> database end to end. Tests use a separate database. The brief sets no response-time target, so there is no formal load test.

## 8. Risks

| Risk | Response |
|---|---|
| Judges expect P101 as the answer | Lead with the comparison in section 1 and show the evidence |
| Only 7 days of surge data | Show cases and ranges, not one confident number |
| Conservative ranking overstates gaps if normal receipts continue | Show the Routine case beside it |
| Time overrun | Checkpoints and cut list above |

## 9. Assumptions

1. Today is 28 Sep 2026, and closing stock that day is available.
2. Unmet orders are lost, not backordered.
3. The P101 customer order is **additional** to forecast demand (the cautious choice).
4. A warehouse keeps 14 days of orders before a transfer out (agreed with the user, because DOC-007 gives no number), and 7 days for its usual customers before a promise from its own stock (also agreed). Both can be changed in settings. Both use the high case: "grows" for P101, the top of the range for others.
5. S201's 8-12 day delay applies to its open P101 POs, counted from the promised date.

## 10. Questions for the organisers

None of these blocks tasks 1-4.

1. What are the P101 order's quantity, warehouse and exact due date?
2. Are external AI services allowed, and may the supplied data be sent to them?
3. May the supplied files be committed to our Git repository? Until confirmed, they stay out of Git.
4. Are there scoring weights or a required submission format?
