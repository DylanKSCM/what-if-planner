"""The "decide by" dates: acting that day works, and a day later doesn't. Each day is played out again by the second simulation."""
import unittest

from helpers import NOTHING, engine, random_case
from second_sim import as_file_says, play_out

COMPANIES = 24


class DecideBy(unittest.TestCase):
    def test_dates_hold_when_every_day_is_tried(self):
        cases = [{**random_case(5000 + n, count=3)[0], "scan": True} for n in range(COMPANIES)]
        full_help, some_help, day_later = 0, 0, 0
        for c, r in zip(cases, engine(cases)):
            data, prompt = c["data"], lambda _: 0
            result = lambda plans: play_out(data, c["events"], plans, as_file_says(data), prompt, prompt)
            nothing = result({})
            keys = {s["key"] for s in r["scan"]}
            for key in keys:
                scans = {s["item"]: s for s in r["scan"] if s["key"] == key}
                saved, net = {i: [] for i in scans}, {i: [] for i in scans}
                for act in range(7 * data["weeks"]):
                    plans = {i: {**NOTHING, **s["plans"][act]} for i, s in scans.items() if s["plans"][act]}
                    played = result(plans) if plans else nothing
                    for i in scans:
                        z, p = nothing[i], played[i] if i in plans else nothing[i]
                        saved[i].append(z["loss"] + z["spend"] - p["loss"] - p["spend"])
                        net[i].append(z["total"] - p["total"])
                for i, s in scans.items():
                    note = f"{c['events']} {key} item {i}"
                    pays = [a for a, x in enumerate(net[i]) if x > 0.005]
                    self.assertEqual(s["last"], pays[-1] if pays else -1, note)
                    if not pays:
                        continue
                    some_help += 1
                    self.assertGreater(net[i][s["last"]], 0, note)
                    if s["last"] + 1 < len(net[i]):
                        self.assertLessEqual(net[i][s["last"] + 1], 0.005, note)
                        day_later += 1
                    best = max(saved[i])
                    if s["full"] >= 0:
                        full_help += 1
                        self.assertGreaterEqual(saved[i][s["full"]], best - 1.0001, note)
                        self.assertTrue(all(x < best - 0.9999 or n <= 0.005 for x, n in list(zip(saved[i], net[i]))[s["full"] + 1:]), note)
        print(f"\ndecide-by dates checked: {some_help} last days, {day_later} of them with a day after, {full_help} full-help days")
        self.assertGreater(min(full_help, some_help, day_later), 40)


if __name__ == "__main__":
    unittest.main()
