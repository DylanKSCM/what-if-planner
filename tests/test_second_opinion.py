"""The page's engine against a second simulation written separately, on many random companies and what-ifs."""
import unittest

from helpers import NOTHING, engine, random_case
from second_sim import as_file_says, as_replay, play_out

COMPANIES, REPLAYS = 80, [0, 17, 49]


class SecondOpinion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = [random_case(1000 + n)[0] for n in range(COMPANIES)]
        for c in cls.cases:
            c["replays"] = REPLAYS
        cls.results = engine(cls.cases)

    def same(self, data, mine, theirs, i, note):
        for k, l in enumerate(data["items"][i]["lines"]):
            self.assertAlmostEqual(mine["lost"][l["location"]], theirs["lost"][k], 5, note)
            if mine["lost"][l["location"]] > 1e-6:
                self.assertEqual(mine["first"].get(l["location"], -1), theirs["first"][k], note)
        for f in ("sales", "loss", "spend", "stock"):
            self.assertAlmostEqual(mine[f], theirs[f], 4, f"{note} {f}")

    def test_every_play_out_agrees(self):
        seen, compared = {}, 0
        for c, r in zip(self.cases, self.results):
            data, keys = c["data"], ["nothing", "order", "second", "faster", "move", "limit"]
            for key in keys:
                plans = {i: o["plan"] for i, it in enumerate(r["items"]) for o in it["options"] if o["key"] == key and key != "nothing"}
                if key != "nothing" and not plans:
                    continue
                full = {i: {**NOTHING, **p} for i, p in plans.items()}
                worlds = [(as_file_says(data), lambda _: 0, lambda _: 0, None)]
                worlds += [(as_replay(data, x["draw"]), x["draw"]["late"].get, x["draw"]["fresh"].get, x["items"]) for x in r["replays"]]
                for wanted, late, fresh, theirs in worlds:
                    mine = play_out(data, c["events"], full, wanted, late, fresh)
                    for i, it in enumerate(r["items"]):
                        if theirs is None:
                            their = it["one"] if key == "nothing" else next((o["one"] for o in it["options"] if o["key"] == key), None)
                        else:
                            their = next((o for o in theirs[i] if o["key"] == key), None)
                        if their:
                            self.same(data, mine[i], their, i, f"{c['events']} {key} item {i}")
                            compared += 1
                seen[key] = seen.get(key, 0) + len(plans)
                seen["switched"] = seen.get("switched", 0) + sum(bool(p["switched"]) for p in plans.values())
        print(f"\n{compared:,} item play-outs compared; plans by kind: {seen}")
        self.assertGreater(compared, 2500)
        for key in ("order", "second", "faster", "move", "limit", "switched"):
            self.assertGreater(seen.get(key, 0), 5, f"too few {key} cases to mean anything: {seen}")


if __name__ == "__main__":
    unittest.main()
