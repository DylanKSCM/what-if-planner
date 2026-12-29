"""Read the input files and check them. Anything wrong stops the run with a plain message."""
import csv
import json
import math
from datetime import date
from pathlib import Path

COLUMNS = {
    "locations": ["location"],
    "suppliers": ["supplier", "lane", "transit_days"],
    "items": ["item", "name", "group", "supplier", "price", "empty_shelf_cost", "limit_cuts_sales_by"],
    "sources": ["item", "supplier", "unit_cost", "minimum_units", "lead_days"],
    "stock": ["location", "item", "on_hand"],
    "expected_sales": ["week", "location", "item", "units"],
    "orders": ["order", "status", "supplier", "item", "location", "units", "ships", "due", "faster_days", "faster_cost_per_unit"],
    "past_sales": ["week", "location", "item", "expected", "sold"],
    "past_deliveries": ["supplier", "promised", "arrived"],
    "transfers": ["from", "to", "days", "cost_per_unit"],
}
SETTINGS = {"today", "replays", "seed", "holding_cost_a_year", "leftover_cost"}
FEWEST_WEEKS, FEWEST_DELIVERIES = 8, 5


class InputError(Exception):
    """A problem in the input that a person has to fix."""


def read_folder(folder):
    folder, tables = Path(folder), {}
    for name, columns in COLUMNS.items():
        path = folder / f"{name}.csv"
        if not path.exists():
            raise InputError(f"{path} is missing.")
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            missing = [c for c in columns if c not in (reader.fieldnames or [])]
            if missing:
                raise InputError(f"{name}.csv has no column called {', '.join(missing)}.")
            tables[name] = list(reader)
    path = folder / "settings.json"
    try:
        tables["settings"] = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        raise InputError(f"{path} can't be read: {e}") from None
    return tables


class Row:
    """One line of a table, with checks that name the file and the line."""

    def __init__(self, table, number, values):
        self.where, self.values = f"{table}.csv line {number}", values

    def fail(self, why):
        raise InputError(f"{self.where}: {why}")

    def text(self, column):
        value = str(self.values.get(column) or "").strip()
        return value or self.fail(f"{column} is empty.")

    def number(self, column, low=0.0, high=math.inf, blank=None, whole=False):
        raw = str(self.values.get(column) if self.values.get(column) is not None else "").strip()
        if not raw and blank is not None:
            return blank
        try:
            value = float(raw)
        except ValueError:
            self.fail(f"{column} should be a number, not '{raw}'.")
        if not math.isfinite(value) or not low <= value <= high or (whole and value != int(value)):
            limits = f"from {low:g} to {high:g}" if high < math.inf else f"{low:g} or more"
            self.fail(f"{column} should be a {'whole ' if whole else ''}number, {limits}, not {raw}.")
        return int(value) if whole else value

    def day(self, column):
        raw = self.text(column)
        try:
            return date.fromisoformat(raw).toordinal()
        except ValueError:
            self.fail(f"{column} should be a date like 2026-01-31, not '{raw}'.")

    def known(self, column, names, what):
        value = self.text(column)
        return value if value in names else self.fail(f"{what} '{value}' isn't in {what}s.csv.")


def check(tables):
    """Turn the tables into the one structure the page works from. Days are counted from today, which is day 0."""
    rows = {name: [Row(name, i, r) for i, r in enumerate(tables[name], 2)] for name in COLUMNS}
    settings = tables["settings"]
    if not isinstance(settings, dict) or set(settings) != SETTINGS:
        raise InputError(f"settings.json should have exactly these: {', '.join(sorted(SETTINGS))}.")
    s = Row("settings", 0, settings)
    s.where = "settings.json"
    today = s.day("today")

    def once(table, columns):
        seen = set()
        for r in rows[table]:
            key = tuple(r.text(c) for c in columns)
            if key in seen:
                r.fail(f"{' / '.join(key)} is there twice.")
            seen.add(key)
            yield r, (key if len(columns) > 1 else key[0])

    locations = [name for _, name in once("locations", ["location"])]
    suppliers = {name: {"name": name, "lane": r.text("lane"), "transit": r.number("transit_days", whole=True), "lates": []}
                 for r, name in once("suppliers", ["supplier"])}
    for r in rows["past_deliveries"]:
        suppliers[r.known("supplier", suppliers, "supplier")]["lates"].append(r.day("arrived") - r.day("promised"))
    for name, x in suppliers.items():
        if len(x["lates"]) < FEWEST_DELIVERIES:
            raise InputError(f"past_deliveries.csv has {len(x['lates'])} for {name}. It needs {FEWEST_DELIVERIES} or more to know how late it runs.")

    items = {}
    for r, code in once("items", ["item"]):
        items[code] = {"code": code, "name": r.text("name"), "group": r.text("group"),
                       "supplier": r.known("supplier", suppliers, "supplier"), "price": r.number("price", 0.01),
                       "empty": r.number("empty_shelf_cost", blank=0.0), "limit": r.number("limit_cuts_sales_by", 0, 0.95, blank=0.0),
                       "sources": [], "lines": [], "where": r}
    if not items or not locations:
        raise InputError("items.csv and locations.csv need at least one line each.")
    for r, (code, name) in once("sources", ["item", "supplier"]):
        r.known("item", items, "item")
        supplier = suppliers[r.known("supplier", suppliers, "supplier")]
        items[code]["sources"].append({"supplier": name, "cost": r.number("unit_cost", 0.01),
                                       "minimum": r.number("minimum_units", whole=True, blank=0),
                                       "lead": r.number("lead_days", supplier["transit"], whole=True)})
    for x in items.values():
        if x["supplier"] not in [y["supplier"] for y in x["sources"]]:
            x["where"].fail(f"sources.csv has no line for {x['code']} from {x['supplier']}, its usual supplier.")
        del x["where"]

    expected = {}
    for r, (_, location, code) in once("expected_sales", ["week", "location", "item"]):
        r.known("location", locations, "location"), r.known("item", items, "item")
        expected.setdefault((code, location), {})[r.day("week") - today] = r.number("units")
    if not expected:
        raise InputError("expected_sales.csv is empty.")
    weeks = max(len(w) for w in expected.values())
    for (code, location), w in expected.items():
        if sorted(w) != [7 * i for i in range(weeks)]:
            raise InputError(f"expected_sales.csv: {code} at {location} needs one line a week for {weeks} weeks, starting today ({date.fromordinal(today)}).")
    past = {}
    for r, (_, location, code) in once("past_sales", ["week", "location", "item"]):
        r.known("location", locations, "location"), r.known("item", items, "item")
        want, sold = r.number("expected"), r.number("sold")
        if r.day("week") >= today:
            r.fail("this week isn't in the past.")
        past.setdefault((code, location), []).append((r.day("week"), sold / want if want else 1.0))
    stock = {(code, location): r.number("on_hand") for r, (location, code) in once("stock", ["location", "item"])}
    for code, location in stock:
        if code not in items or location not in locations:
            raise InputError(f"stock.csv: {code} at {location} isn't in items.csv and locations.csv.")
    for (code, location), w in expected.items():
        history = sorted(past.get((code, location), []))
        if len(history) < FEWEST_WEEKS:
            raise InputError(f"past_sales.csv has {len(history)} weeks for {code} at {location}. It needs {FEWEST_WEEKS} or more to know how much sales swing.")
        if (code, location) not in stock:
            raise InputError(f"stock.csv has no line for {code} at {location}. Put 0 if there is none.")
        items[code]["lines"].append({"location": location, "stock": stock[code, location],
                                     "expected": [w[7 * i] for i in range(weeks)], "ratios": [round(x, 4) for _, x in history]})
    for x in items.values():
        if not x["lines"]:
            raise InputError(f"expected_sales.csv has nothing for {x['code']}.")

    index, orders, seen = {code: i for i, code in enumerate(items)}, [], {}
    for r in rows["orders"]:
        code, status = r.known("item", items, "item"), r.text("status")
        supplier, location = r.known("supplier", suppliers, "supplier"), r.known("location", locations, "location")
        o = {"id": r.text("order"), "status": status, "supplier": supplier, "item": index[code], "location": location,
             "units": r.number("units"), "ships": r.day("ships") - today, "due": r.day("due") - today,
             "fasterDays": r.number("faster_days", blank=0, whole=True), "fasterCost": r.number("faster_cost_per_unit", blank=0.0)}
        if status not in ("placed", "planned"):
            r.fail(f"status should be placed or planned, not '{status}'.")
        if (code, location) not in expected:
            r.fail(f"{code} has no expected sales at {location}.")
        if supplier not in [y["supplier"] for y in items[code]["sources"]]:
            r.fail(f"sources.csv has no line for {code} from {supplier}.")
        if o["due"] < 0:
            r.fail("due is before today. Put the date you now expect it.")
        if o["due"] < o["ships"]:
            r.fail("due is before it ships.")
        if status == "planned" and o["ships"] < 0:
            r.fail("a planned order can't have shipped already.")
        if o["fasterDays"] > o["due"] - max(0, o["ships"]):
            r.fail("faster_days is more than the time left on the way.")
        if seen.setdefault(o["id"], supplier) != supplier:
            r.fail(f"order {o['id']} is already there with another supplier.")
        orders.append(o)
    moves = []
    for r, (start, end) in once("transfers", ["from", "to"]):
        r.known("from", locations, "location"), r.known("to", locations, "location")
        if start == end:
            r.fail("from and to are the same.")
        moves.append({"from": start, "to": end, "days": r.number("days", whole=True), "cost": r.number("cost_per_unit")})
    return {"today": date.fromordinal(today).isoformat(), "weeks": weeks, "locations": locations,
            "suppliers": list(suppliers.values()), "items": list(items.values()), "orders": orders, "moves": moves,
            "settings": {"replays": s.number("replays", 50, 1000, whole=True), "seed": s.number("seed", whole=True),
                         "holding": s.number("holding_cost_a_year", 0, 1), "leftover": s.number("leftover_cost", 0, 1)}}


def load(folder):
    return check(read_folder(folder))
