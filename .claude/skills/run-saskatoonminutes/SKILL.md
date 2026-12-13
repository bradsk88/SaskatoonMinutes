---
name: run-saskatoonminutes
description: Run, preview, screenshot or click through the YXEMinutes site (index tabs, meeting cards, meeting detail pages, footer) with the working-tree templates/CSS/JS and real meeting data, in headless Chrome. Use to check a front-end change looks and works right on desktop or phone width.
---

# Run YXEMinutes

The site is static HTML built by `scripts/build_site.py`. A full build needs
eSCRIBE, the caches and API keys, so this skill skips it: `preview.py`
re-renders the pages with **your working-tree templates** and **the data
already on yxeminutes.ca**, then `driver.mjs` serves them and drives
headless Chrome (click, run JS, screenshot).

Changing how the site looks? The design rules are in `docs/DESIGN.md`.

All paths are relative to the repo root.

## Prerequisites

Nothing to install. Already present in this container:

- Node 22 (built-in `WebSocket` and `fetch`; the driver uses no npm packages).
- Playwright's Chromium at `~/.cache/ms-playwright/chromium-*/chrome-linux64/chrome`.
  The driver finds it; set `CHROME=/path/to/chrome` to override.
- The project venv's packages, used via `PYTHONPATH` (see CLAUDE.md).

## 1. Build the preview

```bash
PYTHONPATH=venv/lib/python3.13/site-packages python3 \
  .claude/skills/run-saskatoonminutes/preview.py
```

Writes `.scratch/preview/index.html`, `style.css` and the detail pages of the
3 newest past meetings (`meeting/<id>.html`). Takes ~2s.

- `--meetings N` renders N newest; extra positional args are meeting ids.
- `--from local` reads `_site/` (the last local full build) instead of the live site.

Re-run after every template/CSS change.

## 2. Drive it (agent path)

```bash
node .claude/skills/run-saskatoonminutes/driver.mjs index.html \
  'shot=tabs@.tabs-wrap' \
  'click=.meeting-tab[data-slug="all"]' \
  "eval=[...document.querySelectorAll('#meetings-list .meeting-card')].length" \
  'shot=all-tab' \
  'scroll=bottom' 'shot=footer@footer'
```

```bash
node .claude/skills/run-saskatoonminutes/driver.mjs \
  meeting/<id>.html size=390x844 'shot=meeting-phone' 'eval=document.title'
```

Steps run in order (`size=` and `scheme=` apply to the whole run, wherever they appear; use separate runs for desktop and phone):

| Step | Does |
|---|---|
| `size=WxH` | viewport (default 1280x900; under 600 wide = phone) |
| `scheme=dark` | dark mode (`prefers-color-scheme`) |
| `click=SELECTOR` | clicks the first match, waits 1s |
| `eval=JS` | prints the JSON result |
| `scroll=bottom\|top\|SELECTOR` | scrolls |
| `hover=SELECTOR` | moves the real mouse over the element (for `:hover` and tooltips) |
| `wheel=SELECTOR` | real mouse-wheel tick over the element; prints page scrollY before/after |
| `shot=NAME` / `shot=NAME@SELECTOR` | viewport / one element (2x) |
| `full=NAME` | whole page |
| `wait=MS` | sleep |

- Screenshots land in `.scratch/preview/shots/NAME.png`. Open them with Read and look.
- The last line is `no script errors`, or the list of exceptions / console errors / failed loads.
- A missing selector throws `no element: ...`; Chrome is still shut down.

## Run (human path)

`python3 scripts/build_site.py` then open `_site/index.html`. Needs eSCRIBE
access and keys; not used or verified here.

## Tests

```bash
PYTHONPATH=venv/lib/python3.13/site-packages python3 -m pytest tests/ -q
```

All pass in any machine time zone (the eSCRIBE date fix, 2026-12-12).

## Gotchas

- **New code, deployed data.** The preview shows template/CSS/JS changes.
  Changes to how `build_site.py` fetches or shapes data, or to summaries,
  will not show: the data is whatever yxeminutes.ca last deployed.
- **`_site/` is gitignored and can be months old.** That's why `live` is
  the default source.
- **Only rendered meeting pages exist.** Clicking a card's "Open" for any
  other meeting gives `not found`. Pass its id to `preview.py`.
- **Static vs dev-server mode.** The index script switches on
  `#preloaded-all-tabs`. The preview is the static (deployed) mode. The
  Flask app (`app/main.py`) is the other mode and calls eSCRIBE live; this
  skill doesn't cover it.
- **The index renders ~300 cards at load.** The driver waits 2.5s after
  navigating before the first step.
- **No `chromium-cli`, no Python/npm Playwright, no `lsof`.** That's why the
  driver talks to Chrome directly and serves the files itself (random
  port), so there's no server to start or kill.
- **Check visibility with `getComputedStyle(x).display`, not class names.**
  A `display:none` rule placed before `.meeting-card { display: block }`
  loses; the class is set but the card still shows.
- **Filter chip slugs are `cat-<name>`**, e.g. `.filter-chip[data-slug="cat-transit"]`.
  Clicking a chip twice turns it off; use `click=#filter-clear` to reset.
- **The video frame loads eSCRIBE's real player** (network needed); give
  it `wait=5000` before `wheel=#video-frame`.
- **`pgrep -f yxe-cdp` always finds something:** it matches its own shell.
  Use `ps` on the pids to check for leftover Chrome.
