"""Render the site's pages with the working-tree templates and real data.

The real build (scripts/build_site.py main) needs eSCRIBE, the caches and
API keys. This skips all of that: it lifts the preloaded JSON out of the
already-built site and feeds it back through render_index_html /
render_meeting_html, so a template, CSS or script change shows up on real
meetings in seconds.

Usage (from the repo root):
    PYTHONPATH=venv/lib/python3.13/site-packages python3 \
        .claude/skills/run-saskatoonminutes/preview.py [--from live|local] \
        [--meetings N] [MEETING_ID ...]

Writes .scratch/preview/{index.html,style.css,meeting/<id>.html}.
"""

import argparse
import json
import os
import re
import shutil
import sys
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, ROOT)

from scripts.build_site import render_index_html, render_meeting_html  # noqa: E402

LIVE = "https://yxeminutes.ca"
OUT = os.path.join(ROOT, ".scratch", "preview")


def read(source: str, path: str) -> str:
    if source == "live":
        with urllib.request.urlopen(f"{LIVE}/{path}", timeout=30) as r:
            return r.read().decode("utf-8")
    with open(os.path.join(ROOT, "_site", path), encoding="utf-8") as f:
        return f.read()


def grab(html: str, element_id: str):
    m = re.search(rf'id="{element_id}">(.*?)</script>', html, re.S)
    return json.loads(m.group(1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="source", choices=["live", "local"], default="live",
                    help="live = yxeminutes.ca (fresh); local = _site/ (last local build)")
    ap.add_argument("--meetings", type=int, default=3,
                    help="also render the N newest past meetings' detail pages")
    ap.add_argument("ids", nargs="*", help="extra meeting ids to render")
    args = ap.parse_args()

    os.makedirs(os.path.join(OUT, "meeting"), exist_ok=True)
    index = read(args.source, "index.html")
    tabs = grab(index, "preloaded-all-tabs")
    html = render_index_html(tabs, grab(index, "preloaded-topics"))
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)
    shutil.copy(os.path.join(ROOT, "app", "static", "style.css"), os.path.join(OUT, "style.css"))
    print("index.html")

    past = sorted(
        (m for slug, t in tabs.items() if slug != "future" for m in t["meetings"]
         if not m.get("is_cancelled")),
        key=lambda m: m["date"], reverse=True,
    )
    ids = [m["meeting_id"] for m in past[: args.meetings]] + args.ids
    for mid in dict.fromkeys(ids):
        try:
            detail = grab(read(args.source, f"meeting/{mid}.html"), "preloaded-meeting")
        except Exception as exc:  # a meeting the source never built
            print(f"meeting/{mid}.html SKIPPED: {exc}")
            continue
        with open(os.path.join(OUT, "meeting", f"{mid}.html"), "w", encoding="utf-8") as f:
            f.write(render_meeting_html(mid, detail))
        print(f"meeting/{mid}.html")


if __name__ == "__main__":
    main()
