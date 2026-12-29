#!/usr/bin/env python3
"""Make the what-if page.

    python run.py                 demo: a made-up importer
    python run.py --data FOLDER   your own files (see README)
"""
import argparse
import sys
from pathlib import Path

from planner.load import InputError, load
from planner.page import write_page
from planner.world import make_world, write_world

ROOT = Path(__file__).resolve().parent
DEMO_SEED = 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, help="folder with your files")
    ap.add_argument("--out", type=Path, default=ROOT / "output" / "what-if.html")
    a = ap.parse_args(argv)
    try:
        folder = a.data or write_world(make_world(DEMO_SEED, tight=-0.6)[0], ROOT / "sample_data")
        data = load(folder)
    except InputError as e:
        print(f"Stopped: {e}", file=sys.stderr)
        return 1
    write_page(data, a.out)
    print(f"{len(data['items'])} items, {len(data['suppliers'])} suppliers, {len(data['locations'])} locations, "
          f"{len(data['orders'])} orders placed or planned over {data['weeks']} weeks.")
    print(f"Nothing has been ordered or changed. Open {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
