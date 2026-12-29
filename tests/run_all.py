#!/usr/bin/env python3
"""Run every test, three files at a time:  python tests/run_all.py"""
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent


def one(path):
    return path.name, subprocess.run([sys.executable, str(path)], capture_output=True, text=True, encoding="utf-8")


if __name__ == "__main__":
    ok, total = True, 0
    with ThreadPoolExecutor(3) as pool:
        for name, r in pool.map(one, sorted(HERE.glob("test_*.py"))):
            print(f"--- {name}: {'ok' if r.returncode == 0 else 'FAILED'}\n{(r.stdout + r.stderr).strip()}")
            ok &= r.returncode == 0
            total += int((re.search(r"Ran (\d+) test", r.stderr) or [0, 0])[1])
    print(f"\n{total} tests, {'all passed' if ok else 'SOME FAILED'}")
    sys.exit(not ok)
