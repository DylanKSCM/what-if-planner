"""A second play-out, written on its own to check the page's engine. It shares no code with it.

It walks the whole company through the calendar one day at a time, from a diary of what happens on each day. The caller
says how much customers want and how late each order runs, so it can repeat a replay or play out a made-up truth.
"""
from collections import defaultdict


def trouble(events, supplier, lane, ships, due):
    """(days late, share that ships) for an order, given what goes wrong."""
    late, share = 0, 1.0
    for e in events:
        leaves_during = 0 <= ships < 7 * e.get("weeks", 0)
        if e["type"] == "late" and e["supplier"] == supplier and leaves_during:
            late += 7 * e["late"]
        if e["type"] == "lane" and e["lane"] == lane and due < 7 * e["weeks"]:
            late += e["days"]
        if e["type"] == "short" and e["supplier"] == supplier and leaves_during:
            share *= e["percent"] / 100
        if e["type"] == "stop" and e["supplier"] == supplier and leaves_during:
            share = 0.0
    return late, share


def price_factor(events, supplier):
    factor = 1.0
    for e in events:
        if e["type"] == "cost" and e["supplier"] == supplier:
            factor *= 1 + e["percent"] / 100
    return factor


def demand_factor(events, group, day):
    factor = 1.0
    for e in events:
        if e["type"] == "demand" and e["group"] in ("*", group) and day < 7 * e["weeks"]:
            factor *= 1 + e["percent"] / 100
    return factor


def play_out(data, events, plans, wanted, late_order, late_new):
    """plans: {item number: plan}. wanted(item number, location, day) is before the what-if. Returns {item number: result}."""
    lanes = {s["name"]: s["lane"] for s in data["suppliers"]}
    end = 7 * data["weeks"]
    diary, paid = defaultdict(list), defaultdict(float)
    price = lambda i, supplier: next(s["cost"] for s in data["items"][i]["sources"] if s["supplier"] == supplier)
    usual = lambda i: price(i, data["items"][i]["supplier"])

    for number, o in enumerate(data["orders"]):
        i = o["item"]
        plan = plans.get(i)
        swap = [s for s in plan["switched"] if s["order"] == number] if plan else []
        if swap:
            other = swap[0]["supplier"]
            diary[max(0, o["due"] + late_new(other))].append((i, o["location"], o["units"]))
            paid[i] += o["units"] * (price(i, other) * price_factor(events, other) - price(i, o["supplier"]))
            continue
        late, share = trouble(events, o["supplier"], lanes[o["supplier"]], o["ships"], o["due"])
        units, arrives = o["units"] * share, o["due"] + late + late_order(o["id"])
        if plan and number in plan["faster"]:
            arrives -= o["fasterDays"]
            paid[i] += units * o["fasterCost"]
        if o["status"] == "planned":
            paid[i] += units * price(i, o["supplier"]) * (price_factor(events, o["supplier"]) - 1)
        diary[max(0, arrives)].append((i, o["location"], units))
    for i, plan in plans.items():
        for n in plan["orders"]:
            # worked out again from the day it was placed and what was asked for, not from the engine's arrival day
            s = next(s for s in data["items"][i]["sources"] if s["supplier"] == n["supplier"])
            transit = next(x["transit"] for x in data["suppliers"] if x["name"] == n["supplier"])
            due = n["placed"] + s["lead"]
            late, share = trouble(events, n["supplier"], lanes[n["supplier"]], due - transit, due)
            diary[max(0, due + late + late_new(n["supplier"]))].append((i, n["location"], n["asked"] * share))
            paid[i] += n["asked"] * share * (s["cost"] * price_factor(events, n["supplier"]) - usual(i))

    shelf = {(i, l["location"]): l["stock"] for i, x in enumerate(data["items"]) for l in x["lines"]}
    result = {i: {"lost": defaultdict(float), "first": {}, "sales": 0.0, "loss": 0.0, "held": 0.0} for i in range(len(data["items"]))}
    for day in range(end):
        for i, place, units in diary[day]:
            shelf[i, place] += units
        for i, plan in plans.items():
            for v in plan["moves"]:
                if v["leaves"] == day:
                    taken = min(v["units"], shelf[i, v["from"]])
                    shelf[i, v["from"]] -= taken
                    paid[i] += taken * v["cost"]
                    days = next(x["days"] for x in data["moves"] if (x["from"], x["to"]) == (v["from"], v["to"]))
                    if days == 0:
                        shelf[i, v["to"]] += taken
                    else:
                        diary[day + days].append((i, v["to"], taken))
        for (i, place), there in list(shelf.items()):
            item, r = data["items"][i], result[i]
            want = wanted(i, place, day) * demand_factor(events, item["group"], day)
            margin = item["price"] - usual(i)
            for lim in plans[i]["limits"] if i in plans else ():
                if lim["location"] == place and lim["from"] <= day <= lim["to"]:
                    turned_down = want * item["limit"]
                    want -= turned_down
                    r["sales"] += turned_down * item["price"]
                    r["loss"] += turned_down * margin
            short = want - there
            if short > 1e-9:
                r["lost"][place] += short
                r["first"].setdefault(place, day)
                r["sales"] += short * item["price"]
                r["loss"] += short * (margin + item["empty"])
            shelf[i, place] = max(0.0, there - want)
            r["held"] += shelf[i, place]
    for i, r in result.items():
        r["left"] = {l["location"]: shelf[i, l["location"]] for l in data["items"][i]["lines"]}
        r["spend"] = paid[i]
        r["stock"] = r["held"] * usual(i) * data["settings"]["holding"] / 365 + sum(r["left"].values()) * usual(i) * data["settings"]["leftover"]
        r["total"] = r["loss"] + r["spend"] + r["stock"]
    return result


def as_file_says(data):
    expected = {(i, l["location"]): l["expected"] for i, x in enumerate(data["items"]) for l in x["lines"]}
    return lambda i, place, day: expected[i, place][day // 7] / 7


def as_replay(data, draw):
    """Four-week blocks of the past, shifted throughout by one past 13-week spell, around the file's own plan."""
    plan, factor = as_file_says(data), {}
    for i, x in enumerate(data["items"]):
        for l in x["lines"]:
            past, total = l["ratios"], sum(l["ratios"])
            n = len(past)
            spell = sum(past[(draw["spell"] % n + k) % n] for k in range(13)) / 13 / (total / n)
            factor[i, l["location"]] = [past[w % n] / (total / n) * spell for w in draw["weeks"]]
    return lambda i, place, day: plan(i, place, day) * factor[i, place][day // 7]
