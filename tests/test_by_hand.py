"""One item, 10 sold a day, worked out by hand.

Stock is 140 today and an order for 140 is due on day 14, leaving on day 5. The file covers 28 days, so as planned nothing
runs out and nothing is left. Price $10, usual cost $4: a missed sale costs $6. Holding and leftovers cost nothing here.
If the order comes 7 days late, days 14 to 20 are missed: 70 units, $420.
"""
import copy
import unittest

from helpers import engine

ONE_WEEK_LATE = [{"type": "late", "supplier": "Main", "late": 1, "weeks": 1}]


def company(**item):
    line = lambda place, stock, a_day: {"location": place, "stock": stock, "expected": [a_day * 7] * 4, "ratios": [1] * 8}
    return {"today": "2026-01-05", "weeks": 4, "locations": ["Here", "There"],
            "suppliers": [{"name": "Main", "lane": "Sea", "transit": 9, "lates": [0] * 5},
                          {"name": "Other", "lane": "Road", "transit": 2, "lates": [0] * 5}],
            "items": [{"code": "A", "name": "Thing", "group": "Things", "supplier": "Main", "price": 10, "empty": 0, "limit": 0,
                       "sources": [{"supplier": "Main", "cost": 4, "minimum": 0, "lead": 28}], "lines": [line("Here", 140, 10)], **item}],
            "orders": [{"id": "O1", "status": "placed", "supplier": "Main", "item": 0, "location": "Here", "units": 140, "ships": 5, "due": 14,
                        "fasterDays": 0, "fasterCost": 0}],
            "moves": [], "settings": {"replays": 50, "seed": 1, "holding": 0, "leftover": 0}}, line


def run(data, events, act=0, **more):
    r = engine([{"data": data, "events": events, "act": act, **more}])[0]
    r["options"] = {o["key"]: o for o in r["items"][0]["options"]}
    return r


class WhatIfs(unittest.TestCase):
    def missed(self, events, change=None):
        data, _ = company()
        if change:
            change(data)
        one = run(data, events)["items"][0]["one"]
        return round(one["lost"][0], 6), one["first"][0]

    def test_each_what_if(self):
        week = lambda **e: [{"weeks": 1, **e}]
        self.assertEqual(self.missed([]), (0, -1))
        self.assertEqual(self.missed(ONE_WEEK_LATE), (70, 14))
        self.assertEqual(self.missed(week(type="short", supplier="Main", percent=50)), (70, 21))      # 70 come and last 7 days
        self.assertEqual(self.missed(week(type="stop", supplier="Main")), (140, 14))
        self.assertEqual(self.missed(week(type="demand", group="Things", percent=100)), (70, 7))      # 140 sold by day 7, then empty until day 14
        self.assertEqual(self.missed(week(type="demand", group="Things", percent=-50)), (0, -1))
        self.assertEqual(self.missed(week(type="lane", lane="Sea", days=3) + [{"type": "cost", "supplier": "Main", "percent": 10}]), (0, -1))
        self.assertEqual(self.missed([{"type": "lane", "lane": "Sea", "days": 3, "weeks": 3}]), (30, 14))

    def test_two_at_once(self):
        # 70 more sold in week one empties the shelf on day 7; the late order comes on day 21 and covers the rest
        both = ONE_WEEK_LATE + [{"type": "demand", "group": "*", "percent": 100, "weeks": 1}]
        self.assertEqual(self.missed(both), (140, 7))

    def test_edges_of_the_window(self):
        def leaves(day):
            return lambda d: d["orders"][0].update(ships=day)
        self.assertEqual(self.missed(ONE_WEEK_LATE, leaves(6))[0], 70)
        self.assertEqual(self.missed(ONE_WEEK_LATE, leaves(7))[0], 0)       # leaves after the trouble is over
        self.assertEqual(self.missed(ONE_WEEK_LATE, leaves(0))[0], 70)
        self.assertEqual(self.missed(ONE_WEEK_LATE, leaves(-1))[0], 0)      # already on its way
        lane = lambda weeks: [{"type": "lane", "lane": "Sea", "days": 3, "weeks": weeks}]
        self.assertEqual(self.missed(lane(2))[0], 0)                        # due on day 14, the first day after two weeks
        self.assertEqual(self.missed(lane(3), leaves(-1))[0], 30)           # a slow lane does catch what's on its way


class Responses(unittest.TestCase):
    def test_second_supplier_and_its_dates(self):
        for minimum, extra, last in ((50, 70, 8), (70, 70, 7)):
            data, _ = company()
            data["items"][0]["sources"].append({"supplier": "Other", "cost": 5, "minimum": minimum, "lead": 12})
            r = run(data, ONE_WEEK_LATE, scan=True)
            self.assertAlmostEqual(r["options"]["second"]["net"], 420 - extra)      # 70 units at $1 more
            dates = next(x for x in r["scan"] if x["key"] == "second")
            # Arrives in time up to day 2. With the minimum at 50, day 8 still saves one day ($60) for $50, and day 9 saves nothing.
            # With it at 70, day 7 saves two days ($120) for $70, and day 8 saves $60 for $70.
            self.assertEqual((dates["full"], dates["last"]), (2, last))

    def test_minimum_is_topped_up(self):
        data, _ = company()
        data["items"][0]["sources"].append({"supplier": "Other", "cost": 5, "minimum": 100, "lead": 12})
        o = run(data, ONE_WEEK_LATE)["options"]["second"]
        self.assertEqual(o["plan"]["orders"][0]["asked"], 100)
        self.assertAlmostEqual(o["net"], 420 - 100)

    def test_order_more_is_hit_by_the_same_trouble(self):
        data, _ = company()
        data["items"][0]["sources"][0]["lead"] = 10                                 # would leave on day 1 and come on day 10
        o = run(data, ONE_WEEK_LATE)["options"]["order"]
        self.assertEqual(o["plan"]["orders"][0]["day"], 17)
        self.assertEqual(o["plan"]["orders"][0]["asked"], 40)                       # days 17 to 20
        stopped = run(data, [{"type": "stop", "supplier": "Main", "weeks": 1}])["items"][0]["refused"]["order"]
        self.assertIn("isn't shipping", stopped)

    def test_faster_freight(self):
        data, _ = company()
        data["orders"][0].update(fasterDays=6, fasterCost=1)
        r = run(data, ONE_WEEK_LATE, scan=True)
        self.assertAlmostEqual(r["options"]["faster"]["net"], 60 * 6 - 140)         # day 15 instead of 21, $1 on 140 units
        dates = next(x for x in r["scan"] if x["key"] == "faster")
        self.assertEqual((dates["full"], dates["last"]), (12, 12))                  # it now leaves on day 12

    def test_move_stock_keeps_what_the_other_place_needs(self):
        data, line = company()
        data["items"][0]["lines"].append(line("There", 200, 5))                     # needs 140, so 60 to spare
        data["moves"] = [{"from": "There", "to": "Here", "days": 4, "cost": 1}]
        r = run(data, ONE_WEEK_LATE, scan=True)
        self.assertEqual(r["options"]["move"]["plan"]["moves"][0]["units"], 60)
        self.assertAlmostEqual(r["options"]["move"]["net"], 60 * 6 - 60)
        dates = next(x for x in r["scan"] if x["key"] == "move")
        self.assertEqual((dates["full"], dates["last"]), (11, 16))                  # arriving on day 15, six days are left to cover

    def test_limit_pays_only_when_an_empty_shelf_costs_extra(self):
        # Half as many sold on days 0 to 20: 105 turned away, nobody finds an empty shelf.
        for empty, net in ((0, 70 * 6 - 105 * 6), (10, 70 * 16 - 105 * 6)):
            data, _ = company(limit=0.5, empty=empty)
            r = run(data, ONE_WEEK_LATE)
            self.assertAlmostEqual(r["options"]["limit"]["net"], net)
            self.assertEqual(r["items"][0]["verdict"]["best"], "limit" if net > 0 else "nothing")

    def test_price_rise_moves_planned_orders_only_if_cheaper_and_in_time(self):
        rise = [{"type": "cost", "supplier": "Main", "percent": 50}]                # $4 becomes $6
        for cost, lead, status, net in ((5, 14, "planned", 140), (5, 15, "planned", None), (6, 14, "planned", None), (5, 14, "placed", None)):
            data, _ = company()
            data["orders"][0]["status"] = status
            data["items"][0]["sources"].append({"supplier": "Other", "cost": cost, "minimum": 0, "lead": lead})
            r = run(data, rise)
            self.assertAlmostEqual(r["options"]["second"]["net"], net) if net else self.assertNotIn("second", r["options"])

    def test_a_tie_is_too_close_to_call(self):
        data, _ = company()
        data["items"][0]["sources"][0]["lead"] = 21                                 # leaves on day 12, after the trouble; comes too late
        data["items"][0]["sources"].append({"supplier": "Other", "cost": 4, "minimum": 0, "lead": 14})
        self.assertTrue(run(data, ONE_WEEK_LATE)["items"][0]["verdict"]["clear"])
        data["items"][0]["sources"][0]["lead"] = 14                                 # now it's as good as the other one
        data["suppliers"][0]["transit"] = 5
        v = run(data, ONE_WEEK_LATE)["items"][0]["verdict"]
        self.assertFalse(v["clear"])
        self.assertAlmostEqual(v["by"], 0)


class Verdict(unittest.TestCase):
    def test_both_cut_offs(self):
        def clear(best, other):
            return engine([{"verdict": [{"key": "a", "net": best}, {"key": "b", "net": other}]}])[0]["clear"]
        self.assertTrue(clear([100] * 3, [90] * 3))                 # ahead by exactly a tenth
        self.assertFalse(clear([100] * 3, [91] * 3))
        self.assertTrue(clear([300, 300, 0], [0, 0, 100]))          # ahead in exactly two thirds
        self.assertFalse(clear([900, 0, 0], [0, 100, 100]))         # far ahead on average, but thanks to one replay


class Chance(unittest.TestCase):
    def test_chance_follows_the_past(self):
        # One delivery in five came a week late. With exactly enough stock to the due date, that's a 20% chance.
        data, _ = company()
        data["suppliers"][0]["lates"] = [0, 0, 7, 0, 0]
        data["settings"]["replays"] = 1000
        r = run(data, [])
        self.assertAlmostEqual(r["items"][0]["lines"][0]["chance"], 0.2, delta=0.04)
        self.assertEqual(r["items"][0]["lines"][0]["first"], -1)

    def test_same_seed_same_answer_and_input_untouched(self):
        data, _ = company()
        data["suppliers"][0]["lates"] = [0, 3, 7, 0, 12]
        kept = copy.deepcopy(data)
        self.assertEqual(run(data, ONE_WEEK_LATE), run(data, ONE_WEEK_LATE))
        self.assertEqual(data, kept)


if __name__ == "__main__":
    unittest.main()
