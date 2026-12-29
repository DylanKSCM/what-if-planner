#!/usr/bin/env python3
"""Is the stated chance of running out honest? Make up companies, play out what really happens, and compare. Needs Node.

    python score.py                       the published companies
    python score.py --first 1 --count 60  others, for trying things out

What really happens comes from the made-up world's own rules, never from the planner's replays, and is played out by the
second simulation in tests/.
"""
import argparse
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "tests"))
from helpers import NOTHING, company, engine, random_events  # noqa: E402
from second_sim import play_out  # noqa: E402

BINS = [(0, 0.05), (0.05, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 0.95), (0.95, 1.01)]
BATCH = 10


def one_batch(job):
    """For each company: what the planner says with and without a what-if, and what then really happened."""
    seeds, bias = job
    companies = []
    for seed in seeds:
        rnd = random.Random(seed)
        data, truth = company(seed, count=12, replays=200, tight=rnd.uniform(0, 2.5), bias=bias)
        companies.append((data, truth, random_events(rnd)))
    rows = []
    for (data, truth, events), said in zip(companies, engine([{"data": d, "events": e} for d, _, e in companies])):
        codes = [x["code"] for x in data["items"]]
        wanted = lambda i, place, day: truth["demand"][codes[i], place][day]
        real = lambda ev, plans: play_out(data, ev, {i: {**NOTHING, **p} for i, p in plans.items()}, wanted, truth["late"].get, truth["fresh"].get)
        plain, hit = real([], {}), real(events, {})
        lines = []
        for i, it in enumerate(said["items"]):
            for l in it["lines"]:
                lines.append(("plan", l["planChance"], l["planFirst"] >= 0, l["location"] in plain[i]["first"]))
                lines.append(("what-if", l["chance"], l["first"] >= 0, l["location"] in hit[i]["first"]))
        inside = []
        for risk, truth_run in ((said["planRisk"], plain), (said["risk"], hit)):
            risk, missed = sorted(risk), sum(r["sales"] for r in truth_run.values())
            inside.append(risk[20] <= missed <= risk[179])
        # Every response the planner costed, against doing nothing, in the same true future.
        costed = {(i, o["key"]): o["net"] for i, it in enumerate(said["items"]) for o in it["options"] if o["key"] != "nothing"}
        gained = {}
        for key in {k for _, k in costed}:
            after = real(events, {i: o["plan"] for i, it in enumerate(said["items"]) for o in it["options"] if o["key"] == key})
            gained.update({(i, key): hit[i]["total"] - after[i]["total"] for i, k in costed if k == key})
        choices = []
        for i, it in enumerate(said["items"]):
            v = it["verdict"]
            if len(it["options"]) > 1:
                best, second = (gained.get((i, k), 0.0) for k in (v["best"], v["next"]))
                choices.append((v["best"], v["clear"], costed.get((i, v["best"]), 0.0), best, best > second))
        rows.append((lines, inside, choices))
    return rows


def table(lines):
    print("| Stated chance | Lines | Average stated | Really ran out |\n|---|---|---|---|")
    for low, high in BINS:
        x = [(c, r) for _, c, _, r in lines if low <= c < high]
        if x:
            name = f"{low:.0%} to {min(high, 1):.0%}"
            print(f"| {name} | {len(x):,} | {sum(c for c, _ in x) / len(x):.0%} | {sum(r for _, r in x) / len(x):.0%} |")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--first", type=int, default=900001)
    ap.add_argument("--count", type=int, default=300)
    ap.add_argument("--bias", type=float, default=0.0, help="plans that are wrong for good, by about this share")
    a = ap.parse_args()
    seeds = list(range(a.first, a.first + a.count))
    with ProcessPoolExecutor(3) as pool:
        rows = [r for batch in pool.map(one_batch, [(seeds[i:i + BATCH], a.bias) for i in range(0, len(seeds), BATCH)]) for r in batch]
    lines = [x for r in rows for x in r[0]]
    print(f"{len(rows)} made-up companies, seeds {seeds[0]} to {seeds[-1]}, {len(lines) // 2:,} lines (one item at one location), 20 weeks each" + (f", plans wrong for good by about {a.bias:.0%}" if a.bias else ""))
    for which, title in (("plan", "As planned"), ("what-if", "With one or two random what-ifs")):
        mine = [x for x in lines if x[0] == which]
        print(f"\n{title}")
        table(mine)
        ran = [x for x in mine if x[3]]
        print(f"Of {len(ran):,} lines that really ran out, the file's own play-out alone showed {sum(x[2] for x in ran) / len(ran):.0%}.")
        inside = [r[1][which == "what-if"] for r in rows]
        print(f"The likely range for sales missed held the truth in {sum(inside) / len(inside):.0%} of companies. The aim is 80%.")
    choices = [c for r in rows for c in r[2]]
    acted = [c for c in choices if c[0] != "nothing"]
    print(f"\nResponses: {len(choices):,} items had one to weigh up. For {len(acted):,} the planner said to act.")
    print("| | Items | Beat the runner-up | Beat doing nothing |\n|---|---|---|---|")
    for clear, name in ((True, "Called best"), (False, "Too close to call")):
        x = [c for c in acted if c[1] == clear]
        if x:
            print(f"| {name} | {len(x):,} | {sum(c[4] for c in x) / len(x):.0%} | {sum(c[3] > 0 for c in x) / len(x):.0%} |")
    print("\n| Response chosen | Items | Stated gain | Real gain |\n|---|---|---|---|")
    for key in ["order", "second", "faster", "move", "limit", None]:
        x = [c for c in acted if key in (None, c[0])]
        if x:
            stated, real = (f"${sum(c[k] for c in x) / len(x):,.0f}".replace("$-", "-$") for k in (2, 3))
            print(f"| {key or 'all'} | {len(x):,} | {stated} | {real} |")


if __name__ == "__main__":
    main()
