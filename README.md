# What-If Planner

Takes a supply plan and asks what happens if something goes wrong: a supplier ships late, demand jumps, a port slows down. You see what runs out, when, what it costs, which responses are worth it, and the last day to decide.

![The page: pick a what-if, move the sliders, and read what breaks first, what it costs, what looks best and when to decide](docs/what-if.png)

The company and all its numbers are made up.

## Try it

Needs Python 3.9 or later and a browser. Nothing to install.

```
python run.py
```

It makes up an importer with 40 items, 3 suppliers and 2 warehouses, and tells you which page to open. The page works on its own, with no server. Nothing is ever ordered or changed.

## What you can ask

**What if** a supplier ships late, ships only part, stops, or raises prices; demand goes up or down for a group; or a port or lane gets slower. You can combine two.

**What could we do?** Order more now, use a second supplier, pay for faster freight on a placed order, move stock, limit sales per customer, or do nothing. It only offers what your files say is possible.

## How it works

1. **Play out the plan, one day at a time.** Deliveries arrive, stock moves, customers buy. If the shelf is empty, the sale is lost. It isn't made up later.
2. **Change what the what-if changes,** such as a due date or a quantity, and play it out again.
3. **Size each response** to cover the shortage, up to the supplier's minimum. New orders are hit by the same trouble as the old ones.
4. **Replay it 200 times** with sales swings and late deliveries taken from your own past. That gives a range and a chance of running out, not one number.
5. **Compare.** A response is worth the profit on the sales it saves, less the higher price, freight, moving, holding and leftovers. If the lead is small or shaky, it says "too close to call".
6. **Find the last day to decide** by trying every possible day.

There's no optimiser, and it doesn't forecast. Open any item to see the arithmetic and the week-by-week stock.

**One engine.** The calculation exists once, in JavaScript (`page/engine.js`). The sliders need it in the browser, and a second copy in Python could drift away from it. The tests run that same file in Node.

## Is the stated chance honest?

`python score.py` makes up 300 companies, plays out what really happens, and compares. These are the results of the first run on companies not used while building it, with one or two random what-ifs each ([full output](docs/first_final_run.txt)):

| Stated chance of running out | Lines | Average stated | Really ran out | If plans are wrong for good* |
|---|---|---|---|---|
| 0% to 5% | 165 | 2% | **8%** | 20% |
| 5% to 20% | 401 | 12% | 16% | 26% |
| 20% to 40% | 823 | 30% | 31% | 38% |
| 40% to 60% | 1,229 | 50% | 52% | 53% |
| 60% to 80% | 1,661 | 70% | 72% | 69% |
| 80% to 95% | 1,061 | 86% | 86% | 82% |
| 95% to 100% | 1,860 | 99% | 99% | 98% |

A line is one item at one location. *A separate run where each item's plan is always too high or too low, typically by about 10%.

- **The middle is honest, the low end isn't quite.** "Almost no chance" happened 8% of the time, and 11% with no what-if. The page never shows less than "under 10%".
- **It trusts your expected sales.** If they're always too low for an item, the chances are too low as well. The page warns when past sales ran 10% or more off plan.
- **The likely range** for missed sales held the truth in 78% of companies. The aim is 80%.
- **"Looks best" usually was.** When it named a best choice for an item, that beat the runner-up 94% of the time. When it said "too close to call", 52%.
- **Gains were about right:** $3,730 an item stated, $3,754 real. Moving stock did worst, at $62 stated and $10 real.

**What flatters these numbers:** the same author made the companies and the tool. The first version was far too sure of itself: "0% to 5%" really meant about 16%. I fixed that using other companies from the same generator, so the method suits them. The what-ifs also happen exactly as described, and in the main run the plans are right on average. Real trouble is messier.

```
python tests/run_all.py          21 tests, about 10 seconds (needs Node)
python score.py                  the table above, under a minute (needs Node)
python tests/browser_check.py    optional: uses the page in Chrome (needs Playwright)
```

The tests include cases worked out by hand and a second simulation, written separately in Python. The two agree on 4,288 item play-outs from 80 random companies. For 59 "decide by" dates, the second simulation tried every day: acting on the last day pays, and a day later doesn't.

## Use your own data

`python run.py --data FOLDER`. The demo writes a full set to `sample_data/` to copy from.

| File | Columns |
|---|---|
| `items.csv` | item, name, group, supplier (the usual one), price, empty_shelf_cost (extra cost per missed sale, can be blank), limit_cuts_sales_by (0.25 = a quarter, blank = no limit allowed) |
| `sources.csv` | item, supplier, unit_cost, minimum_units, lead_days (order to arrival). One line for every supplier that can make it |
| `suppliers.csv` | supplier, lane, transit_days |
| `locations.csv` | location |
| `stock.csv` | location, item, on_hand |
| `expected_sales.csv` | week, location, item, units. Weekly, starting today |
| `orders.csv` | order, status (`placed` or `planned`), supplier, item, location, units, ships, due, faster_days and faster_cost_per_unit (blank = not possible) |
| `transfers.csv` | from, to, days, cost_per_unit |
| `past_sales.csv` | week, location, item, expected, sold. At least 8 weeks, a year is better |
| `past_deliveries.csv` | supplier, promised, arrived. At least 5 for each supplier |
| `settings.json` | today, replays, seed, holding_cost_a_year and leftover_cost (shares of unit cost) |

If something is wrong, it stops and says which file and line to fix.

## Limits

- Each item gets one response. Two together might do better.
- Responses are worked out only for items that run short in the file's own play-out. Others show their risk, but no response.
- Responses cover the expected shortage, with nothing extra for bad luck.
- Items don't affect each other: no substitutes, shared containers or budget.
- A limit per customer never sells more units. It pays only if an empty shelf costs you more than the lost sale.
- If past sales were low because the shelf was empty, the replays will think demand was low.
- Trouble after the last week in the file isn't seen.
- The page was checked in Chrome on Windows, at computer and phone sizes. The tests were run on Python 3.9 and 3.14.

---

The page's look comes from the [Single-File Dashboard Kit](https://github.com/DylanKSCM/single-file-dashboard-kit), copied into `page/kit`.

*Built by Dylan Krpan. Everything here is made up.*
