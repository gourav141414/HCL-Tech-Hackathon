# Handoff

## Status
All six stages are built and working. A self-review found eight points: the first four are fixed, and the rest are in the README under "Known limits" (user decision). Next is rehearsal.

## Done & Verified
- Read the full challenge brief and all three workbook sheets.
- Profiled data quality and ran a preliminary forecast backtest using temporary scripts outside the repo.
- Wrote `IMPLEMENTATION_PLAN.md` on branch `feat/supply-intelligence` (from `d7db561`).
- Wrote `ARCHITECTURE.md`, the beginner-friendly explanation for the ideation round.
- Wrote `HLD.md` and `docs/hld.html` (source of `docs/hld.png`): one picture for the judges. Everything on it is built. Update the figures if they change.
- Wrote `DESIGN.md`: stock runway, demo flow, colours, font and UI rules. Contrast and equal-width digits were checked.
- **Stage 1 (tasks 1-2):**
  - `backend/app/`: `ingest.py` reads and validates, `checks.py` finds data problems, `risk.py` calculates shortages, `pipeline.py` runs it all, `api.py` serves it.
  - `frontend/src/`: `RiskOverview.tsx` and `DataProblems.tsx`.
  - Endpoints: `/api/health`, `/api/risks`, `/api/data-issues`.
- **Stage 2 (task 3):**
  - `backend/app/forecast.py`: smoothing x weekday, jump rule, P101 cases. `backtest.py`: five methods on six past weeks, plus ranges.
  - Endpoints: `/api/forecasts/{product}`, `/api/evaluation`.
  - `frontend/src/`: `ProductPage.tsx`, `OrdersChart.tsx`, `EvidencePage.tsx`, `router.tsx`. Data problems moved to the Evidence page.
  - Result: 11.6% error, against 11.6% (Poisson, a tie) and 11.8% (gradient boosting) for ML. `test_real_data.py` fails if these change, so the docs stay right.
- **Stage 3 (task 4):**
  - `backend/app/supply.py`: three supply cases and the reason each supplier order is or is not counted. `risk.py`: day-by-day stock with dated arrivals, and the runway bars.
  - `/api/risks` returns every case; `/api/forecasts/{product}` adds undelivered orders.
  - `frontend/src/`: `Runway.tsx` (in `RiskOverview.tsx`), `SupplySection.tsx` (in `ProductPage.tsx`).
  - Result: P108 is the most short in all three cases (867, 867, 305).
- **Stage 4 (task 5):**
  - `backend/app/options.py`: options, next steps and promise limits for every product that is short, plus P101. Uses current documents only. Rules and supplier offers are in `config.py`.
  - Endpoints: `/api/options/{product}`, `/api/promise/{product}`. Tables: `options`, `next_steps`, `promise_limits`.
  - `frontend/src/OptionsSection.tsx` (in `ProductPage.tsx`): next steps, escalation note, options timeline, promise calculator.
  - Result: P101 promise by 4 Oct is 440 (WH-WEST), 519 (WH-SOUTH) or 757 (WH-NORTH) without the 814 doubtful units. Recomputed separately from stored stock and forecast.
- **Stage 5 (task 6):**
  - `backend/app/questions.py` reads the question (key phrases) and searches documents (TF-IDF). `answers.py` builds the answer from stored results. `text.py` has shared wording helpers.
  - Endpoint: `/api/ask?question=`. Page: `/ask?q=`, in `frontend/src/AskPage.tsx`. The P101 page now leads to it, and it leads to Evidence.
  - Result: 21 of 24 unseen questions read correctly, the other 3 declined. Right document in the top three for 21 of 22. Known miss: "Can the system place orders by itself?" (DOC-017).
- **Stage 6 (tasks 7-9):**
  - The 7 and 14 day stock rules are settings (`PROMISE_KEEPS_DAYS`, `TRANSFER_KEEPS_DAYS` in `.env`). The `settings` table saves the values used, so screens always match the results.
  - Ask answer shortened from 3.4 to 2.5 screens: one column, and a document opens below the fact that cites it. Evidence lists what we assumed.
  - Wide tables use `TableBox` in `ui.tsx`, so the keyboard can scroll them on phones.
  - `README.md` covers the brief's deliverables 1 and 4, `docs/DEMO.md` covers 3, and `docs/API.md` lists the API.
  - Clean start checked: copied the shareable files to an empty folder, then `make setup`, `make test` and `make start` worked. The demo script ran without problems at 1280 x 720 and 1920 x 1080 with outside requests blocked. Every page passes automated accessibility checks (axe) at projector and phone size. A second computer and a real rehearsal are still to do.
- **After the self-review:**
  - `backtest.py`: ML models learn orders as a share of each warehouse's own 28-day average.
  - Risk page says when the top two are within 10%, and which is ahead by value. P101 page compares the brief with the data (`brief_checks` table, `compare_with_brief` in `checks.py`). Evidence page shows bias and the promotions limit, and names PO10471 as counted.
- 259 backend and 24 frontend tests pass. Checked in a browser at 1280 x 720, 1920 x 1080 and phone width.

## Remaining
- [ ] Run it on the second laptop as a backup, and rehearse the demo twice with `docs/DEMO.md`
- [ ] Only if the user asks: AI wording for answers (off by default, needs the organisers' permission)

## Exact Next Step
Fix anything the user finds in review or rehearsal. Do not add features.

## Architecture & Decisions
- React + Tailwind, FastAPI, SQLite, no Docker (user decision, replaces the procedure default). App runs on port 8000; live reload uses 5173. Optional settings are in `.env.example`; `make` reads them from `.env`.
- Consult the user before any decision that affects the idea.
- Planning date is 2026-09-28. Forecast `Customer_Orders`, not `Units_Sold`.
- P108 has the largest projected 7-day gap; P101 is the named customer commitment. Report both (user decision).
- Ledger closing stock is the stock position, because POs and ledger receipts do not reconcile.
- Smoothing x weekday is the forecast; the best ML model ties, so the simpler one stays (user decision).
- P101 cases (user decision): fades = normal in 7 days, holds = last week's level, grows = another 40%. For a product that jumped, fades and grows are its range.
- Risk levels at 2, 7 and 14 days (user decision). Supplier orders promised by today do not count without a new date.
- P108 (867) and P109 (838) are close until open orders are counted: P109 then falls to 525. By value P109 is ahead (INR 908k against 893k).
- A warehouse keeps 14 days of high-case orders before a transfer out (user decision). It keeps 7 days before a promise from its own stock (user decision). Both are presented as assumptions that can be changed in settings.
- No login in the core build; LLM rewording is optional, added last and off by default (user decision).
- Skills: the eight original project skills, plus `frontend-design` from `anthropics/skills` (commit `c82f95b`, Apache 2.0). Follow it and `DESIGN.md` for all UI work. Other optional skills in the procedure are not installed.
- The app stores one set of results. Each `make data` replaces it in one step; a failed load keeps the old results.
- A row is short in 7 days exactly when its level is Critical or High. Level limits are in `config.py`.
- `data/` is ignored by Git. Each person copies the workbook to `data/supply_chain_dataset.xlsx`.

## Run & Test Commands
```bash
make setup   # once
make start   # load data, build, open http://localhost:8000 (PORT=8001 if it is busy)
make test    # all tests
make reset   # reload the demo data
```

## Blockers / Failed Attempts
- Matching questions to example questions with TF-IDF read only 16 of 22 unseen questions correctly and was overconfident, so key phrases replaced it.
- FastAPI can open and use a SQLite connection in different threads, which caused 500 errors in the browser. Fixed in `db.py`, with a test.
- The Claude app's preview launcher cannot read `~/Documents` on this Mac. Start the server with `make start` instead.
- Test runs print a harmless `httpx` deprecation warning.
- Organiser questions are in plan section 10.
