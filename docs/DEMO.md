# Demo script

About five minutes. Say it in your own words.

## Before you start

1. Run `make start` and open http://localhost:8000. Do this before you are called.
2. Set the browser zoom to 100% and close other tabs.
3. Open the [diagram](hld.png) in a second tab.

## The demo

| Step | Do | Say |
|---|---|---|
| 1. Risk overview | Point at P108, then the dashed line on P101 | "Planners ask what runs out before help arrives. Each bar is a warehouse's stock over 14 days, and a red line means none. P108 is empty everywhere. The brief points to P101, but it can cover this week." |
| | Select "Open orders arrive", then "Weekly deliveries continue" | "Deliveries are uncertain, so we show three cases. P108 is the most short in all three." |
| | Point at the line about P108 and P109 | "These two are close: 867 against 838 units, and by value P109 is ahead. P108 is clearly worse once we count open orders, because P109 has three on the way and P108 has none." |
| 2. P108 | Select P108. Point at "What to do next" and the note | "No warehouse has any to move. So the app says to escalate today, writes the note, and lists who to call." |
| 3. P101 | Select "Compare with P101". Point at the options | "P101 orders jumped about 70% in a week. Solid bars are set by company policy, hatched ones are only likely. Only the transfer is sure to arrive before the deadline." |
| | Select "Check" with 300 units from WH-WEST | "The order's size is not in the data, so the planner enters it. Yes, if 300 units leave WH-NORTH by 29 September." |
| | Scroll to "Where the brief and the data differ" | "The brief says orders rose 40% and the main supplier provides 35%. The data says 45% to 70%, and 23% to 32%. We show both and use the data." |
| 4. Ask | Select "Ask about the whole situation" | "This is the exact question from the brief. Facts, estimates and supplier messages are kept apart." |
| | Select DOC-004, then point at "Gaps and conflicts" | "Every fact has a source we can open. It also says what is missing, and where S206's promise and its past do not agree." |
| 5. Evidence | Select "See how accurate this forecast is" | "We tested five methods on six past weeks. Ours was off by 11.6%. The best machine learning model ties, so we kept the simpler, explainable one. It missed the P101 jump, so we show three cases there." |

**Finish with:** "The app shows what we know, what we estimate and what we don't know. The planner decides."

## Likely questions

**Where is the AI or machine learning?**
In the forecast, we trained two machine learning models and tested them against simpler methods. The best one ties with our method at 11.6%, so we kept the simpler one, because a planner can follow how it works. Document search uses TF-IDF, a standard way to match text.

**If machine learning ties, why not use it?**
It would add complexity without better answers. Both missed the P101 jump. With more history, the machine learning model may pull ahead, and it is already in our test, so we would see it.

**Is P108 really worse than P109?**
On units with nothing arriving, it is too close to call: 867 against 838. By value P109 is ahead, at INR 908k against 893k. P108 comes first because no supplier order is on the way that we can count. Once open orders are counted, it is 867 against 525.

**Is your forecast too high or too low?**
About 1% too low overall. For P101 it was about 9% too low, because of the jump, so we plan P101 promises on orders rising another 40%.

**Did you use promotions?**
No. We checked past promotion days and found no clear effect, and no future dates are supplied. We list it as a limit.

**Why not use generative AI?**
A planner must be able to trust each number. Our answers use saved results and quoted documents, so the same question always gets the same answer. AI could reword them later.

**The brief says orders rose 40%. Why do you say 70%?**
It depends on the period. The last 14 days are up 45% on the four weeks before, which fits the brief. The last 7 days alone are up about 70%, so most of the rise is very recent.

**The brief says the main supplier provides 35%. Do you use that?**
No. In the supplied orders, S201 has 23% of P101 units overall, and 32% since 30 August. We use the order records.

**Why is P101 not your top risk?**
It has 2,695 units in stock and P108 has none. P101 matters because of the customer order, so we show both.

**Why does each warehouse keep 7 days of stock?**
The company documents ask for a buffer but give no number, so it is our assumption, and it can be changed in the settings file. It has little effect. From 3 to 14 days, what WH-WEST can safely promise only moves between 440 and 474 units.

**And the 14 days before a transfer?**
Also our assumption, and this one matters more. At 7 days, WH-WEST could promise 836 units instead of 440, but WH-NORTH would be left with less.

**What if deliveries do arrive?**
If the usual weekly deliveries come, P108 is about 305 units short instead of 867. It is still the most short.

**How do you know the data is right?**
We don't, so we check it. We found 101 problems and show them all. The biggest is 814 units of P101 in WH-NORTH that no delivery explains.

**What would it take to use this for real?**
Live stock data, a login, a larger database, and someone to check each new supplier notice.

## If something goes wrong

| Problem | Fix |
|---|---|
| The page says results could not be loaded | Run `make start` again |
| "Address already in use" | Run `make start PORT=8001` and open http://localhost:8001 |
| Numbers look wrong | Run `make reset`, then refresh the page |
| Nothing works | Show the screenshots in `data/backup-screenshots/`, or the diagram |

The screenshots are not in Git, because they quote the supplied documents. Copy that folder to the second laptop.
