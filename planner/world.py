"""Make up an importer: its files, and (for the scores only) what really happens next, which the tool never sees."""
import csv
import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

PAST_WEEKS, WEEKS = 52, 20
THINGS = {"Kitchen": ["Cast pan", "Mixing bowl", "Kettle", "Knife block", "Storage jar", "Oven dish", "Chopping board", "Spice rack"],
          "Lighting": ["Desk lamp", "Floor lamp", "Lantern", "Wall light", "String lights", "Night light", "Clip lamp", "Shade"],
          "Garden": ["Planter", "Hose reel", "Hand trowel", "Folding chair", "Bird feeder", "Watering can", "Trellis", "Side table"],
          "Storage": ["Basket", "Shelf unit", "Shoe rack", "Hook rail", "Fabric bin", "Drawer set", "Crate", "Coat stand"],
          "Textiles": ["Throw", "Cushion", "Bath towel", "Door mat", "Apron", "Table runner", "Curtain pair", "Tea towel set"]}
# name, lane, days on the way, days from order to arrival, days between deliveries
SUPPLIERS = [("Ash", "West port", 35, 70, 28), ("Birch", "South port", 28, 56, 28), ("Cedar", "Road", 4, 21, 14)]
PLACES = [("North warehouse", 0.6), ("South warehouse", 0.4)]


def poisson(rnd, average):
    if average > 60:
        return max(0, round(rnd.gauss(average, math.sqrt(average))))
    limit, n, p = math.exp(-average), 0, rnd.random()
    while p > limit:
        n, p = n + 1, p * rnd.random()
    return n


def make_world(seed, count=40, today=date(2026, 1, 5), tight=0.0, bias=0.0):
    """Returns (tables, truth). `tight` takes away weeks of cover. `bias` makes plans wrong for good, by about that share."""
    rnd = random.Random(seed)
    day = lambda n: (today + timedelta(days=n)).isoformat()
    swing = rnd.uniform(0.06, 0.22)          # how far an item's sales wander from its plan, for weeks at a time
    shared = rnd.uniform(0.02, 0.08)                 # weeks that are good or bad for everything
    late = {name: (rnd.uniform(-1, 4), rnd.uniform(2, 7)) for name, *_ in SUPPLIERS}
    lateness = lambda name: round(late[name][0] + rnd.gauss(0, 1) * late[name][1] / 2 + (rnd.expovariate(1 / late[name][1]) if rnd.random() < 0.3 else 0))
    t = {k: [] for k in ("items", "sources", "stock", "expected_sales", "orders", "past_sales", "past_deliveries")}
    t["locations"] = [{"location": p} for p, _ in PLACES]
    t["suppliers"] = [{"supplier": n, "lane": lane, "transit_days": way} for n, lane, way, *_ in SUPPLIERS]
    t["transfers"] = [{"from": a, "to": b, "days": 4, "cost_per_unit": 1.5} for a, _ in PLACES for b, _ in PLACES if a != b]
    t["settings"] = {"today": today.isoformat(), "replays": 200, "seed": 7, "holding_cost_a_year": 0.2, "leftover_cost": 0.1}
    for name, *_ in SUPPLIERS:
        for k in range(24):
            promised = -400 + 16 * k
            t["past_deliveries"].append({"supplier": name, "promised": day(promised), "arrived": day(promised + lateness(name))})
    common = [rnd.gauss(0, shared) for _ in range(PAST_WEEKS + WEEKS)]
    truth = {"demand": {}, "late": {}, "fresh": {n: lateness(n) for n, *_ in SUPPLIERS}}
    names = [(g, x) for g, xs in THINGS.items() for x in xs]
    for i in range(count):
        group, thing = names[i * (len(names) // count) if count < len(names) else i % len(names)]
        code, who = f"{group[0]}{i + 101}", rnd.choices([0, 1, 2], [45, 35, 20])[0]
        supplier, _, way, lead, cycle = SUPPLIERS[who]
        cost = round(rnd.uniform(4, 40), 2)
        t["items"].append({"item": code, "name": thing, "group": group, "supplier": supplier, "price": round(cost * rnd.uniform(1.7, 2.4), 2),
                           "empty_shelf_cost": rnd.choice(["", "", round(cost * 0.3, 2)]), "limit_cuts_sales_by": rnd.choice(["", 0.25, 0.35])})
        weekly = rnd.lognormvariate(math.log(50), 0.7)
        t["sources"].append({"item": code, "supplier": supplier, "unit_cost": cost, "minimum_units": round(weekly * 2, -1) or 10, "lead_days": lead})
        for other in range(3):
            if other != who and rnd.random() < (0.6 if other == 2 else 0.25):
                more = rnd.uniform(1.12, 1.4) if other == 2 else rnd.uniform(0.98, 1.15)
                t["sources"].append({"item": code, "supplier": SUPPLIERS[other][0], "unit_cost": round(cost * more, 2),
                                     "minimum_units": round(weekly * rnd.uniform(1, 5), -1) or 10, "lead_days": SUPPLIERS[other][3]})
        first, quick = rnd.randrange(3, cycle + 1), rnd.random() < 0.7
        wave = rnd.uniform(0, 6.28)
        for place, share in PLACES:
            plan = [round(weekly * share * (1 + 0.15 * math.sin(wave + w / 8)), 1) for w in range(PAST_WEEKS + WEEKS)]
            drift, ratio = rnd.gauss(0, swing), []
            wrong = rnd.gauss(0, bias) if bias else 0
            for w in range(PAST_WEEKS + WEEKS):
                drift = 0.8 * drift + 0.6 * rnd.gauss(0, swing)
                ratio.append(math.exp(wrong + drift + common[w] - swing ** 2 / 2))
            for w in range(PAST_WEEKS):
                t["past_sales"].append({"week": day(7 * (w - PAST_WEEKS)), "location": place, "item": code, "expected": plan[w], "sold": poisson(rnd, plan[w] * ratio[w])})
            ahead = plan[PAST_WEEKS:]
            for w, units in enumerate(ahead):
                t["expected_sales"].append({"week": day(7 * w), "location": place, "item": code, "units": units})
            truth["demand"][code, place] = [poisson(rnd, ahead[d // 7] / 7 * ratio[PAST_WEEKS + d // 7]) for d in range(7 * WEEKS)]
            need = lambda a, b: sum(ahead[min(d // 7, WEEKS - 1)] / 7 for d in range(a, b))
            cover = max(0.2, rnd.uniform(1.2, 3.2) - tight)          # weeks of safety stock
            t["stock"].append({"location": place, "item": code, "on_hand": round(need(0, first) + cover * weekly * share)})
            for due in range(first, 7 * WEEKS, cycle):
                ships, status = due - way, "placed" if due < lead else "planned"
                can = quick and status == "placed" and ships >= 0 and who < 2
                key = f"{supplier}-{first % 7}{due:03d}"
                truth["late"].setdefault(key, lateness(supplier))
                t["orders"].append({"order": key, "status": status, "supplier": supplier, "item": code, "location": place,
                                    "units": round(need(due, due + cycle)), "ships": day(ships), "due": day(due),
                                    "faster_days": way - 7 if can else "", "faster_cost_per_unit": round(1 + cost * 0.12, 2) if can else ""})
    return t, truth


def write_world(tables, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        if name == "settings":
            (folder / "settings.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
            continue
        with open(folder / f"{name}.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    return folder
