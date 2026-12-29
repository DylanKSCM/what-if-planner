#!/usr/bin/env python3
"""Optional: use the demo page in Chrome at two sizes and in both themes. Needs Playwright and Chrome.

    python run.py
    python tests/browser_check.py [--shots FOLDER]
"""
import argparse
import sys
from itertools import product
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGE = Path(__file__).resolve().parent.parent / "output" / "what-if.html"
KINDS = ["late", "short", "stop", "demand", "lane", "cost"]

ap = argparse.ArgumentParser()
ap.add_argument("--shots", type=Path)
shots, bad = ap.parse_args().shots, []
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    for (width, height), theme in product(((1280, 800), (390, 844)), ("light", "dark")):
        page = browser.new_page(viewport={"width": width, "height": height}, color_scheme=theme)
        problems = []
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
        page.on("request", lambda r: problems.append(r.url) if not r.url.startswith(("file:", "data:")) else None)
        page.goto(PAGE.as_uri())
        page.wait_for_timeout(1800)
        wide = lambda: page.evaluate("document.documentElement.scrollWidth > innerWidth")
        words = lambda: page.inner_text("#short")
        if shots:
            page.screenshot(path=shots / f"{width}-{theme}.png")
            page.click(".it summary")
            page.wait_for_timeout(300)
            page.screenshot(path=shots / f"{width}-{theme}-full.png", full_page=True)
        before = words()
        page.fill("#one-late", "9")
        page.wait_for_timeout(700)
        if words() == before:
            problems.append("moving a slider changes nothing")
        for kind in KINDS:
            page.select_option("#one [data-kind]", kind)
            page.wait_for_timeout(500)
            page.evaluate("document.querySelectorAll('.it').forEach(d => d.open = true)")
            page.wait_for_timeout(300)
            text = page.inner_text("main")
            problems += [f"{kind}: '{w}' on the page" for w in ("NaN", "undefined", "Infinity", "null") if w in text]
            if wide():
                problems.append(f"{kind}: the page scrolls sideways")
        page.click("#add")
        page.fill("#act", "20")
        page.wait_for_timeout(700)
        if " and sales of everything" not in words():
            problems.append("the second what-if isn't used")
        if page.evaluate("[...document.querySelectorAll('.tw')].some(t => t.scrollWidth > t.clientWidth + 1)"):
            problems.append("a table is cut off")
        page.click("#theme")
        if page.evaluate("document.documentElement.dataset.theme") == theme:
            problems.append("the theme button does nothing")
        print("PASS" if not problems else "FAIL", width, theme, *problems)
        bad += problems
    browser.close()
sys.exit(1 if bad else 0)
