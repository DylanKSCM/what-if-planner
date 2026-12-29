"""Small companies for the tests, and a way to run the page's engine from Python."""
import json
import random
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from planner.load import check          # noqa: E402
from planner.world import make_world    # noqa: E402

NOTHING = {"orders": [], "faster": [], "moves": [], "limits": [], "switched": []}


def engine(cases):
    node = shutil.which("node")
    if not node:
        raise SystemExit("The tests need Node 18 or later to run the page's engine. The tool itself doesn't.")
    done = subprocess.run([node, str(ROOT / "tests" / "engine_cli.js")], input=json.dumps({"cases": cases}).encode(), capture_output=True)
    if done.returncode:
        raise RuntimeError(done.stderr.decode())
    return json.loads(done.stdout)


def as_text(tables):
    """The tables as they'd come out of the CSV files."""
    return {k: v if k == "settings" else [{c: str(x) for c, x in r.items()} for r in v] for k, v in tables.items()}


def company(seed, count=6, replays=50, **more):
    tables, truth = make_world(seed, count=count, **more)
    tables["settings"]["replays"] = replays
    return check(as_text(tables)), truth


def random_events(rnd, how_many=None):
    late = lambda: {"type": "late", "supplier": rnd.choice(["Ash", "Birch", "Cedar"]), "late": rnd.randint(1, 8), "weeks": rnd.randint(1, 16)}
    makers = [late,
              lambda: {"type": "short", "supplier": rnd.choice(["Ash", "Birch", "Cedar"]), "percent": rnd.randrange(10, 95, 5), "weeks": rnd.randint(1, 16)},
              lambda: {"type": "stop", "supplier": rnd.choice(["Ash", "Birch", "Cedar"]), "weeks": rnd.randint(1, 20)},
              lambda: {"type": "demand", "group": rnd.choice(["*", "Kitchen", "Lighting", "Garden"]), "percent": rnd.randrange(-40, 85, 5), "weeks": rnd.randint(1, 20)},
              lambda: {"type": "lane", "lane": rnd.choice(["West port", "South port", "Road"]), "days": rnd.randint(1, 40), "weeks": rnd.randint(1, 16)},
              lambda: {"type": "cost", "supplier": rnd.choice(["Ash", "Birch", "Cedar"]), "percent": rnd.randrange(5, 65, 5)}]
    return [rnd.choice(makers)() for _ in range(how_many if how_many is not None else rnd.choice([1, 1, 2]))]


def random_case(seed, **more):
    rnd = random.Random(seed)
    data, truth = company(seed, tight=rnd.uniform(0, 2.5), **more)
    for item in data["items"]:                         # shake it up, so that every kind of response comes up often
        for line in item["lines"]:
            line["stock"] = round(line["stock"] * rnd.choice([0.5, 1, 1, 4]))
        for source in item["sources"]:
            source["cost"] = round(source["cost"] * rnd.uniform(0.85, 1.15), 2)
            source["minimum"] = rnd.choice([0, source["minimum"]])
    for o in data["orders"]:
        if o["status"] == "placed" and rnd.random() < 0.5 and o["due"] - max(0, o["ships"]) > 3:
            o["fasterDays"], o["fasterCost"] = rnd.randint(2, o["due"] - max(0, o["ships"])), round(rnd.uniform(0.2, 4), 2)
    return {"data": data, "events": random_events(rnd), "act": rnd.choice([0, 0, 0, rnd.randint(1, 60)])}, truth
