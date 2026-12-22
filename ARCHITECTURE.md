# Architecture

How our Supply Chain Intelligence system works, from the Excel file to the planner's screen.

Forecast and shortage numbers here match the app as of stage 3.

## 1. The idea in one minute

A company sells electronic parts from three warehouses. Its planners find out about shortages too late.

Our app answers three questions:

1. How much will customers order in the next 7 days?
2. Which products will run out, and where?
3. What can the planner do about it?

The brief talks about product P101. When we checked the data, we found a bigger problem: **P108 has no stock in any warehouse** and could fall about 867 units short next week. P101 has enough stock overall, but most of it is in one warehouse, and a priority customer is waiting for an order.

So we show both: P108 as the biggest shortage, and P101 as the urgent customer promise.

The app only advises. A person makes every decision.

## 2. The whole flow

```mermaid
flowchart TD
    X[Excel file: orders, stock, deliveries, documents] --> L[1. Load and check]
    L --> DB[(SQLite database)]
    DB --> F[2. Forecast demand]
    F --> R[3. Find shortages]
    R --> O[4. List options]
    O --> A[5. Answer questions]
    DB -->|documents| A
    R --> W[Web app]
    O --> W
    A --> W
```

## 3. Each step

### Step 1: Load and check the data

We read the Excel file into a database and look for problems, such as missing orders or deliveries that don't match the stock records.

We flag problems instead of quietly fixing them. For example, 37 order values are missing. We mark them as missing, because treating them as zero would make demand look lower than it is.

### Step 2: Forecast demand

We predict daily orders for the next 7 days, for each product in each warehouse. The method looks at two things:

- **Recent orders**, with newer days counting more.
- **Day of the week**, because Fridays and Saturdays are busier.

We use customer *orders*, not *sales*. When a shelf is empty, sales are zero even though people still want the product.

To test it, we hid a week of real data, predicted it, and compared. We did this for each of the last 6 weeks:

| Method | Average error |
|---|---|
| Ours: recent orders + day of week | **11.6%** |
| Two machine learning models | 11.6% and 11.8% |
| Plain 7-day average | 13.7% |

The best machine learning model ties with ours, so we kept the simpler one, because it is easier to explain.

Its weak spot is P101, where the average error is about 23%. In the last week, when orders jumped, it was about 38%. No method we tried saw the jump coming. So for P101 we show three cases:

| Case | What happens to orders | WH-WEST stock lasts through |
|---|---|---|
| Fades | Back to normal over 7 days | More than 14 days |
| Holds | Stay at last week's level | 7 Oct |
| Grows | Rise another 40%, like the rise in the brief | 4 Oct, the deadline we assume |

These cases do not include the priority order, because the brief does not give its size.

For other products we show a likely range. It is built to hold 80% of past results, and it held 78%.

### Step 3: Find shortages

> Shortage = expected orders − stock we have − deliveries we can count on

| | P108, WH-WEST | P101, WH-WEST |
|---|---|---|
| Stock today | 0 | 394 |
| Expected orders per day | about 45 | about 42 |
| Result | About 315 short in 7 days | Runs out in about 9 days |

Each product and warehouse then gets a level:

| Level | Runs out within |
|---|---|
| Critical | 2 days |
| High | 7 days |
| Watch | 14 days |
| OK | Later than that |

The brief does not set these limits. We chose them: 2 days is too late for any normal fix, 7 days is the week the brief asks about, and 14 days leaves room for a late supplier.

Deliveries are uncertain, so we rank by stock on hand only. Then we show how the picture changes in two other cases:

| If this happens | What we add to stock | P108 short | P109 short |
|---|---|---|---|
| Nothing arrives | Nothing | 867 | 838 |
| Open orders arrive | Supplier orders with a likely date, a little late and a little short | 867 | 525 |
| Weekly deliveries continue | The usual weekly delivery to each warehouse | 305 | 246 |

P108 is the most short every time, but the first line is too close to call. By value, P109 is even ahead (INR 908k against 893k). P108 is clearly worse only once open orders are counted: it has no supplier order we can count, while P109 has three due this week.

We never add the two kinds of delivery together, because they may be the same goods. In past weeks, the usual weekly delivery came on the expected day in 175 of 180 checks.

### Step 4: List options

For each product at risk, the app lists what the planner could do, when it would arrive, what it costs and what to check first.

| Product | Option | Could arrive | Catch |
|---|---|---|---|
| P101 | Move up to 1,254 units from WH-NORTH | 3 Oct | 814 of the units there are doubtful, so count them first |
| P101 | Wait for S201 (142 units) | 29 Sep to 3 Oct | The supplier has given no firm date |
| P101 | Buy from S206 | 2 to 7 Oct | Costs 25% more and may miss the deadline |
| P101 | Order from S205 | 4 to 9 Oct | It has not offered this. The dates come from its past orders |
| P108 | Order from S205 | 3 to 8 Oct | Same as above |
| P108 | Chase two unconfirmed orders (196 units) | Not known | Both are already past their promised dates |
| P108 | Move stock | Not possible | No warehouse has any to spare |

For P108, the app also writes a short note the planner can use to escalate the shortage.

**How much P101 can we promise by 4 October?** The brief doesn't give the order's size, so the planner enters it and the app checks it.

| Order ships from | Sure | If the doubtful stock is there |
|---|---|---|
| WH-WEST | 440 | 1,254 |
| WH-SOUTH | 519 | 1,333 |
| WH-NORTH | 757 | 1,571 |

These share the same spare stock, so they can't be added together. We work them out for the "grows" case. Every warehouse first keeps at least 7 days of its own forecast, and 14 days before it sends any to another warehouse. Both numbers are our assumptions and can be changed in the settings file.

The app never moves stock, buys or promises anything. A person decides.

### Step 5: Answer questions

The planner asks: *"Which product is most at risk next week, what do suppliers say, and what can we do?"*

The app works in three steps:

1. **Read the question.** It looks for key phrases, such as "at risk" or "promise", and picks out any product, quantity, warehouse and date. It shows how it read the question, so the planner can spot a mistake.
2. **Collect the facts.** Numbers come from steps 2 to 4. Supplier messages about the product are added, newest first.
3. **Build the answer** in labelled parts:

| Part | Example |
|---|---|
| Confirmed | P108 has no stock in any warehouse (stock records) |
| Estimate | P108 could be about 867 units short by 5 Oct, likely 785 to 983 (forecast) |
| Suppliers say | "Shipments may be delayed by 8 to 12 days. The notice is provisional..." (DOC-004) |
| Options | Move stock from WH-NORTH, up to 1,254 units. Arrives 3 Oct (DOC-001) |
| Gaps and conflicts | S206 says 4 to 9 days, but its past P101 orders took 7 to 13 |

Every fact shows its source, and selecting a document opens it right below the fact. We quote suppliers word for word, so nothing is lost or made up. Two of the 20 documents are out of date. The app names them but does not use them.

It answers two kinds of question: what is at risk and what we can do, and how much P101 we can promise. For anything else, it says it can't answer and shows the closest documents.

**Does it work?** We wrote our own test questions, so this is a small check:

- **Reading the question:** on 24 new questions, it got 21 right. It said it couldn't answer the other 3, and never gave a wrong answer. We then added their wording.
- **Finding documents:** the right one was in the top three for 21 of 22 questions.

We first tried matching each question to the most similar example. It got only 16 of 22 new questions right, and it read "What time is it?" as a customer question. Key phrases were more reliable.

This works without generative AI, so the same question always gets the same answer. If the organisers allow it, we can later add an AI model to make the wording more natural. It would not be allowed to change numbers or sources.

## 4. What the planner sees

The main picture is a **stock runway**: a 14-day timeline with one bar for each product and warehouse. The bar ends when the stock runs out. A solid bar is covered by the stock we have, a hatched bar may be covered, and a thin red line means no stock.

We walk through the screens in this order:

| Screen | Question it answers |
|---|---|
| Risk overview | What will run out, and where? |
| P108 | How bad is it, and what can we do? |
| P101 | Can we keep the customer promise? |
| Ask | What do the numbers and documents say together? |
| Evidence | Why should we trust this? |

On every screen, solid means we are sure and hatched means we are not. Layout, colours and demo steps are in [DESIGN.md](DESIGN.md).

## 5. Tools

| Part | Tool | Why |
|---|---|---|
| Screens | React, Tailwind CSS | Quick to build clean pages |
| Backend | Python, FastAPI | Python is strong for data work, and FastAPI connects it to the screens |
| Database | SQLite | One file and nothing to install. Enough for about 3,300 rows |
| Forecast | pandas, scikit-learn | Standard data and machine learning tools |
| Document search | TF-IDF (scikit-learn) | Matches important words. Enough for 20 short documents |

With many users or live data, we would move to a bigger database such as PostgreSQL.

## 6. Build order

We build one stage at a time and check it before starting the next.

| Stage | What works at the end |
|---|---|
| 1 | Data is loaded, and a basic risk list shows in the browser |
| 2 | Tested forecast with accuracy results |
| 3 | Shortages, including what happens if deliveries arrive |
| 4 | Options for P101 and P108 |
| 5 | Ask page with sources |
| 6 | Finished screens, full test run and demo practice |
| Optional | AI wording for answers |

## 7. What we assume, and what we can't know

- "Today" is 28 September 2026, the last day in the data.
- The brief gives no quantity or warehouse for the P101 customer order. We show how much can safely be promised instead.
- The company documents ask warehouses to keep a buffer but give no number. The 7 and 14 days are our choice, and both can be changed in the settings file. The 7 has little effect: from 3 to 14 days, what WH-WEST can safely promise only moves between 440 and 474 units.
- WH-NORTH's P101 stock grew by at least 90 units a day for 8 days, with no matching supplier deliveries. Someone should check it is really there.
- We have only 7 days of data on the P101 jump, so that forecast is uncertain.
- There is no login, live data connection or automatic buying. The brief does not ask for them.

## 8. Words to know

| Word | Meaning |
|---|---|
| Forecast | An estimate of future orders based on past orders |
| Stockout | When a product has run out |
| Purchase order (PO) | An order the company places with a supplier |
| Lead time | Days between ordering and receiving |
| Backtest | Testing a forecast on past days where we know the answer |
| API | How the screens ask the backend for data |
