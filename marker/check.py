"""Look for marks that were probably slips: saved twice by accident, or never moved.

python marker/check.py data/marks-open-2.json
"""
import json
import re
import sys
from pathlib import Path

HASTY_SECONDS = 4


def doubtful(items: list[dict], marks: list[dict]) -> dict[int, str]:
    """Photo number (as the page counts, from 1) to what looks wrong with its mark."""
    by_id, found, before = {m["id"]: m for m in marks}, {}, None
    for number, item in enumerate(items, 1):
        m = by_id.get(item["id"])
        if m is None or m["status"] != "ok":
            before = None
            continue
        drag = m["e"] - item["e0"], m["n"] - item["n0"]
        if max(map(abs, drag)) < 0.01:
            found[number] = "never moved"
        elif before and max(abs(a - b) for a, b in zip(drag, before)) < 0.01:
            found[number] = "moved exactly like the photo before"
        elif m["seconds"] < HASTY_SECONDS:
            found[number] = f"saved after {m['seconds']} seconds"
        before = drag
    return found


def page_items(html: str) -> list[dict]:
    return json.loads(re.search(r'<script id="items" type="application/json">(.*?)</script>', html, re.S)[1])


if __name__ == "__main__":
    page = Path(__file__).resolve().parent / "out" / Path(sys.argv[1]).name.replace("marks-", "mark-").replace(".json", ".html")
    bad = doubtful(page_items(page.read_text(encoding="utf8")), json.loads(Path(sys.argv[1]).read_text(encoding="utf8")))
    print("\n".join(f"photo {k}: {v}" for k, v in bad.items()) or "no doubtful marks")
