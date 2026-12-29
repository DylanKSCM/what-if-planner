"""Bad input stops with a plain message, and the page is self-contained and safe."""
import contextlib
import copy
import io
import re
import tempfile
import unittest
from pathlib import Path

from helpers import as_text, check, make_world
import run
from planner.load import InputError
from planner.page import write_page
from planner.world import write_world


class BadInput(unittest.TestCase):
    good = as_text(make_world(3, count=3)[0])

    def stops(self, says, table, line, **change):
        t = copy.deepcopy(self.good)
        (t[table] if table == "settings" else t[table][line]).update(change)
        with self.assertRaises(InputError) as e:
            check(t)
        self.assertIn(says, str(e.exception))

    def test_plain_messages(self):
        check(self.good)
        self.stops("items.csv line 2: price should be a number, not 'ten'", "items", 0, price="ten")
        self.stops("stock.csv line 3: on_hand should be a number, 0 or more", "stock", 1, on_hand="-1")
        self.stops("not nan", "stock", 1, on_hand="nan")
        self.stops("due is before today", "orders", 0, due="2025-12-30", ships="2025-12-01")
        self.stops("due is before it ships", "orders", 0, due="2026-01-06", ships="2026-01-07")
        self.stops("should be a date like", "orders", 0, due="01/02/2026")
        self.stops("status should be placed or planned", "orders", 0, status="maybe")
        self.stops("supplier 'Nobody' isn't in suppliers.csv", "orders", 0, supplier="Nobody")
        self.stops("faster_days is more than", "orders", 0, faster_days="400")
        self.stops("is there twice", "items", 0, item=self.good["items"][1]["item"])
        self.stops("one line a week", "expected_sales", 0, week="2026-01-06")
        self.stops("isn't in the past", "past_sales", 0, week="2026-01-05")
        self.stops("limit_cuts_sales_by should be a number, from 0 to 0.95", "items", 0, limit_cuts_sales_by="0.96")
        self.stops("settings.json: replays", "settings", 0, replays=10)
        self.stops("settings.json should have exactly", "settings", 0, extra=1)

    def test_too_little_past(self):
        t = copy.deepcopy(self.good)
        t["past_deliveries"] = [r for r in t["past_deliveries"] if r["supplier"] != "Ash"] + [r for r in t["past_deliveries"] if r["supplier"] == "Ash"][:4]
        with self.assertRaisesRegex(InputError, "has 4 for Ash. It needs 5"):
            check(t)
        t["past_deliveries"].append(next(r for r in self.good["past_deliveries"] if r["supplier"] == "Ash"))
        check(t)

    def test_command_stops_without_a_page(self):
        with tempfile.TemporaryDirectory() as d:
            err, out = io.StringIO(), Path(d) / "page.html"
            with contextlib.redirect_stderr(err):
                self.assertEqual(run.main(["--data", d, "--out", str(out)]), 1)
            self.assertIn("locations.csv is missing", err.getvalue())
            self.assertFalse(out.exists())


class Page(unittest.TestCase):
    def test_names_cannot_become_html(self):
        t = copy.deepcopy(self_good())
        t["items"][0]["name"] = "</script><img src=x onerror=alert(1)>"
        with tempfile.TemporaryDirectory() as d:
            html = write_page(check(t), Path(d) / "p.html").read_text(encoding="utf-8")
        self.assertNotIn("<img", html)
        self.assertEqual(html.count("</script>"), 4)
        self.assertNotRegex(html, r"/\*(DATA|APP|ENGINE|KIT_\w+)\*/|<!--REPLAYS-->")
        self.assertFalse(re.findall(r"""(?:src|href)=["']https?:""", html))

    def test_demo_files_can_be_read_back(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            write_world(make_world(4, count=3)[0], Path(d) / "in")
            self.assertEqual(run.main(["--data", str(Path(d) / "in"), "--out", str(Path(d) / "p.html")]), 0)


def self_good():
    return BadInput.good


if __name__ == "__main__":
    unittest.main()
