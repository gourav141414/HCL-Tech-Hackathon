# UI and demo flow

How the app looks and how we walk through it in the demo. Used with the `frontend-design` skill in `.agents/skills/`.

## The main idea: the stock runway

A planner's real question is "what runs out before help arrives?" So the main picture is a 14-day timeline. Each row is one product in one warehouse, and the bar shows how long its stock lasts. The solid part is covered by today's stock even if orders are high. The hatched part needs low orders or a delivery. The planner can switch between nothing arriving, open orders arriving and weekly deliveries continuing.

It is the one bold element in the app. Everything around it stays quiet.

```
Risk overview    Products    Ask    Evidence

P108 is out of stock in all three warehouses.
P101 can cover the week, but a priority order is due by 4 Oct.

                28 Sep            4 Oct                   12 Oct
P108  WH-WEST   ------------------------------------------   315 short in 7 days
      WH-SOUTH  ------------------------------------------   280 short in 7 days
      WH-NORTH  ------------------------------------------   272 short in 7 days
P109  WH-WEST   ------------------------------------------   330 short in 7 days
      WH-SOUTH  ------------------------------------------   298 short in 7 days
      WH-NORTH  ====--------------------------------------   210 short in 7 days
P101  WH-WEST   ==================|=========--------------   lasts to 7 Oct
      WH-SOUTH  ==================|=================------   lasts to 9 Oct
      WH-NORTH  ==================|=======================   spare stock

=  stock covers demand     -  no stock     |  P101 order due
```

The first screen opens with two plain sentences and this chart, not a row of number cards.

## Demo flow

Each screen answers one question and leads to the next.

| Step | Screen | Question it answers | Leads to |
|---|---|---|---|
| 1 | Risk overview | What will run out? | Select P108 |
| 2 | P108 | How bad is it, and what can we do? | "Compare with P101" |
| 3 | P101 | Can we keep the customer promise? | "Ask about the whole situation" |
| 4 | Ask | What do the numbers and documents say together? | "See how accurate this forecast is" |
| 5 | Evidence | Why should we trust this? | End |

P101's page shows every option on the same timeline, so the deadline problem is visible at a glance:

```
                        28 Sep            4 Oct                   12 Oct
WH-WEST stock           ==================|=========--------------   lasts to 7 Oct
Transfer from WH-NORTH                 #  |                          arrives 3 Oct
S201, 142 units            ::::::::::::   |                          29 Sep to 3 Oct, not confirmed
S201, 102 units                           |              :::::::::   9 to 13 Oct, not confirmed
S206, if accepted today             ::::::|::::::::                  2 to 7 Oct, 25% more

#  planned date     :  possible dates     |  P101 order due
```

The 4 Oct deadline is our assumption, and the screen says so.

### What makes it smooth

- Results are calculated before the demo, so pages open without a long wait.
- The selected product stays selected on every screen.
- A source document opens right below the fact that cites it, so the planner does not lose their place.
- Every screen has its own web address, so refresh and Back work.
- Nothing jumps while loading.
- Fonts are stored in the app. The core demo needs no internet.

## Look

**Colours**

| Name | Value | Used for |
|---|---|---|
| Floor | `#EDF0F1` | Page background |
| Paper | `#FFFFFF` | Tables and charts |
| Ink | `#17242D` | Main text |
| Slate | `#52616B` | Secondary text |
| Petrol | `#1F5A70` | Stock, links, buttons |
| Red | `#B3261E` | No stock, Critical |
| Amber | `#8A5300` | High |

Watch uses Slate. OK has no colour, because it needs no attention. All text colours have a contrast of at least 5.5:1 on both backgrounds.

**Font:** Barlow. It has the plain look of road signs and vehicle plates, which suits warehouses, and its numbers can line up in tables. Prices are written as "INR 430".

**Size:** body text 16px or larger, key numbers 20px or larger, tested at 1280 x 720 for a projector.

**Solid means we are sure, hatched means we are not.** Forecasts, supplier dates without confirmation and assumptions are always hatched and labelled. The brief asks us to separate estimates from confirmed facts, so the design does it everywhere.

## Rules

- Never rely on colour alone. Petrol and red are almost equally dark, so "no stock" is a thin line instead of a full bar, and it has a text label.
- Left-align text and right-align numbers.
- Use tables and lines for structure, not a grid of identical rounded cards.
- No gradients, glow, emojis, decorative icons, all-caps labels or invented numbers.
- One animation only: the runway bars draw once when the app opens. It is off for people who prefer reduced motion.
- Buttons say what they do: "Compare with P101", not "Submit".
- Empty and error screens say what happened and what to do next.
- Everything works by keyboard.

## Checks before the demo

1. Screenshots of all five steps at 1280 x 720 and 1920 x 1080.
2. Design and accessibility review, then fix what we find.
3. Full walk-through twice from a fresh start, once with the internet off.
4. Keep the final screenshots as a backup in case the live demo fails.
