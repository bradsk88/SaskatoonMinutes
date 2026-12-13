"""Print the CSS icon rules for style.css from Lucide (ISC licence).

Each icon becomes a data-URI SVG in a custom property, which style.css
paints as a mask in currentColor (see docs/DESIGN.md, rule 1). Edit a
map below, run this, and paste the block it prints over the matching
lines in app/static/style.css.

    python3 scripts/make_icon_css.py topic   # .badge-cat-* lines
    python3 scripts/make_icon_css.py ui      # .ui-icon-* lines
"""
import re
import sys
import urllib.parse
import urllib.request

LUCIDE = "https://unpkg.com/lucide-static@1.91.0/icons/{}.svg"

# Topic filter slug -> Lucide icon.
TOPIC = {
    "homelessness": "key", "housing": "house", "zoning-dev": "map",
    "transit": "bus", "active-transport": "bike", "traffic": "car",
    "greenspace": "trees", "small-business": "store",
    "infrastructure": "road", "public-safety": "shield",
    "recreation": "hockey-stick", "property-tax": "receipt",
    "arts-culture": "palette", "environment": "recycle",
}

# Interface icons: .ui-icon-<name> -> Lucide icon.
UI = {
    "play": "play", "pause": "pause", "paperclip": "paperclip",
    "chevron-right": "chevron-right", "arrow-left": "arrow-left",
    "arrow-right": "arrow-right", "arrow-up": "arrow-up",
    "chevrons-left": "chevrons-left", "chevrons-right": "chevrons-right",
    "rss": "rss",
}

# Drawn filled rather than outlined: a play or pause button reads as a
# solid shape at small sizes.
FILLED = {"play", "pause"}


def data_uri(name: str) -> str:
    svg = urllib.request.urlopen(LUCIDE.format(name)).read().decode()
    body = re.search(r"<svg[^>]*>(.*)</svg>", svg, re.S).group(1)
    body = re.sub(r"\s*\n\s*", "", body).replace("currentColor", "black")
    fill = "black" if name in FILLED else "none"
    svg = ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' "
           f"fill='{fill}' stroke='black' stroke-width='2' "
           "stroke-linecap='round' stroke-linejoin='round'>"
           + body.replace('"', "'") + "</svg>")
    return "data:image/svg+xml," + urllib.parse.quote(svg, safe="=:/' ,.-")


def main(kind: str) -> None:
    if kind == "topic":
        for slug, name in TOPIC.items():
            print(f'.badge-cat-{slug} {{ --topic-icon: url("{data_uri(name)}"); }} /* {name} */')
    else:
        for cls, name in UI.items():
            print(f'.ui-icon-{cls} {{ --ui-icon: url("{data_uri(name)}"); }} /* {name} */')


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "topic")
