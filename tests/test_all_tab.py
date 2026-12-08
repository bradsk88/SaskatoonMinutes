"""The All tab and the footer's source link.

Source-level assertions over the templates, like
test_page_identity_contract.py: the page is plain JavaScript with no
test harness.
"""

import os
import re

from scripts.build_site import render_index_html

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, "app", "templates", "index.html")
BASE = os.path.join(ROOT, "app", "templates", "base.html")


def _read(path: str) -> str:
    return open(path, encoding="utf-8").read()


def test_all_tab_is_the_first_tab_in_the_strip():
    html = _read(INDEX)
    strip = html[html.index('class="tabs-inner"'):]
    first = re.search(r'data-slug="([^"]+)"', strip).group(1)
    assert first == "all"


def test_all_tab_survives_the_static_build():
    html = render_index_html({}, {})
    assert 'data-slug="all"' in html
    assert html.index('data-slug="all"') < html.index('data-slug="future"')


def test_all_tab_is_pinned_ahead_of_future_when_sorted():
    assert "const pinned = ['all', 'future'];" in _read(INDEX)


def test_all_tab_leaves_out_the_future_tab():
    html = _read(INDEX)
    body = html[html.index("function allTabData()"):]
    assert "slug === 'future'" in body[:body.index("function sortTabsByRecency")]


def test_footer_links_the_source():
    assert "https://github.com/bradsk88/SaskatoonMinutes" in _read(BASE)


def test_all_tab_hides_cards_a_filter_does_not_match():
    html = _read(INDEX)
    body = html[html.index("function applyFilters()"):]
    body = body[:body.index("function resetMeetingList")]
    assert "activeTypeSlug === 'all'" in body
    assert "'meeting-card-hidden'" in body


def test_hidden_card_rule_outranks_the_card_display_rule():
    css = open(os.path.join(ROOT, "app", "static", "style.css"), encoding="utf-8").read()
    rule = re.search(r"\.meeting-card\.meeting-card-hidden\s*\{[^}]*\}", css)
    assert rule and "display: none" in rule.group(0)


def test_video_frame_does_not_scroll():
    # eSCRIBE's player page overflows the frame; a scrollable frame
    # swallows mouse-wheel ticks meant for the page.
    html = _read(os.path.join(ROOT, "app", "templates", "meeting.html"))
    frame = re.search(r'<iframe id="video-frame"[^>]*>', html).group(0)
    assert 'scrolling="no"' in frame


def test_all_tab_filter_note_does_not_promise_more_on_scroll():
    html = _read(INDEX)
    body = html[html.index("function applyFilters()"):]
    body = body[:body.index("function resetMeetingList")]
    note = re.search(r"allTab\s*\?\s*(\"[^\"]*\"|'[^']*')", body).group(1)
    assert "Scroll" not in note
