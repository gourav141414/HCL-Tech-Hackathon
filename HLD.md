# High-level design

How the app works, from the Excel file to the planner's screen.

![High-level design diagram: data is loaded and checked, demand is forecast, shortages are found, results are stored in a database, and an API serves them to the screens](docs/hld.png)

[Open the full-size picture](docs/hld.png) to put it on a slide. To change it, edit [docs/hld.html](docs/hld.html).

## Explain it in two minutes

Point at each part from left to right, then follow P108 along the bottom.

| Point at | Say |
|---|---|
| Supplied data | "We were given one Excel file with orders and stock, supplier orders, and company documents." |
| 1. Load and check | "First we check it. We found 101 problems. We show them and never hide them. A missing number stays missing, because zero would make demand look too low." |
| 2. Forecast demand | "We predict orders from recent days and the day of the week. We tested five methods on six past weeks. Ours was off by 11.6%. The best machine learning model ties, so we kept the simpler, explainable one." |
| 3. Find shortages | "We compare stock with expected orders, day by day. Because deliveries are uncertain, we show three cases." |
| 4. List options | "For each problem we list what the planner can do: when it arrives, what it costs and what to check first. For P101 we also show how much we can safely promise." |
| Database | "All results are saved in one step. If a new file is broken, the last good results stay." |
| API and screens | "Pages only read saved results, so they open fast and always show the same numbers." |
| 5. Answer questions | "A planner can type a question. The answer separates confirmed facts from estimates, quotes the suppliers and shows a source for every fact. If it can't answer, it says so." |
| P108 | "P108 has no stock anywhere. It ends up 867 units short, and it is still the most short in all three delivery cases. No warehouse has any to move, so the app suggests escalating today and chasing two late orders. The planner decides." |

## Why we built it this way

| Choice | Reason |
|---|---|
| Calculate once, then only read | Pages are fast, and every screen shows the same numbers |
| Simple forecast instead of machine learning | The best machine learning model only ties with it, and the simple one is easier to explain |
| SQLite | One file is enough for about 3,300 rows. With many users or live data we would move to PostgreSQL |
| No AI-written answers in the core | The same question always gets the same answer. AI wording can be added later without changing numbers |

More detail is in [ARCHITECTURE.md](ARCHITECTURE.md).
