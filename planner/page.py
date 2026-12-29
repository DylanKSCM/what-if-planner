"""Put the data, the engine and the styles into one self-contained HTML file."""
import json
import re
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "page"


def write_page(data, path):
    text = lambda *names: "\n".join((PAGE / n).read_text(encoding="utf-8") for n in names)
    parts = {
        "/*KIT_CSS*/": text("kit/brand.css", "kit/dashboard.css", "kit/glass-motion.css"),
        "/*KIT_JS*/": text("kit/motion.js"), "/*ENGINE*/": text("engine.js"), "/*APP*/": text("app.js"),
        "<!--REPLAYS-->": str(data["settings"]["replays"]),
        # "<" is written as a code so that nothing in the data can close the script tag
        "/*DATA*/": json.dumps(data, separators=(",", ":")).replace("<", "\\u003c"),
    }
    page = re.sub("|".join(map(re.escape, parts)), lambda m: parts[m.group()], text("template.html"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(page.encode("utf-8"))
    return path
