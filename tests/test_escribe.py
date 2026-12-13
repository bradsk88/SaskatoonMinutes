import pytest

from app.escribe import (
    _clean_html,
    _extract_bookmarks,
    _extract_meeting_info,
    _extract_minutes,
    _extract_recommendations,
    _extract_votes,
    _insert_recesses,
    _mark_brief_items,
    _parse_escribemeetings_date,
    _propagate_timestamps,
)
from app.models import AgendaItem, Meeting  # noqa: F401


# ── _parse_escribemeetings_date ──────────────────────────────────────


class TestParseEscribemeetingsDate:
    # Real Start values from eSCRIBE, with their FormattedStart. The
    # answer must not depend on the machine's time zone.
    def test_winter_morning(self):
        # "Wednesday, 18 November 2026 @ 9:30 AM"
        assert _parse_escribemeetings_date("/Date(1795012200000)/") == "2026-11-18"

    def test_summer_morning(self):
        # "Wednesday, 24 June 2026 @ 9:30 AM"
        assert _parse_escribemeetings_date("/Date(1782307800000)/") == "2026-06-24"

    def test_late_evening_keeps_its_day(self):
        # 11:30 PM on 24 June 2026 as eSCRIBE would store it: 03:30 UTC
        # on the 25th.
        assert _parse_escribemeetings_date("/Date(1782358200000)/") == "2026-06-24"

    @pytest.mark.parametrize("tz", ["UTC", "America/Regina", "Asia/Tokyo"])
    def test_same_date_in_any_machine_zone(self, tz, monkeypatch):
        import time
        monkeypatch.setenv("TZ", tz)
        time.tzset()
        try:
            assert _parse_escribemeetings_date("/Date(1795012200000)/") == "2026-11-18"
        finally:
            monkeypatch.undo()
            time.tzset()

    def test_non_matching(self):
        assert _parse_escribemeetings_date("not-a-date") == "not-a-date"


# ── _clean_html ──────────────────────────────────────────────────────


class TestCleanHtml:
    def test_strips_tags(self):
        assert _clean_html("<b>Hello</b> <i>world</i>") == "Hello world"

    def test_no_tags(self):
        assert _clean_html("No tags here") == "No tags here"

    def test_div_with_class(self):
        assert _clean_html("<DIV class='foo'>text</DIV>") == "text"

    def test_table_cells_get_spaces(self):
        html = (
            "<TD class='VoterVote'>In Favour: (5)</TD>"
            "<TD class='VotesUsers'>Councillor A, and Councillor B</TD>"
            "</TR><TR><TD class='VoterVote'>Against: (4)</TD>"
            "<TD class='VotesUsers'>Councillor C, and Councillor D</TD>"
        )
        result = _clean_html(html)
        assert "(5) Councillor A" in result
        assert "B Against:" in result


# ── _extract_bookmarks ──────────────────────────────────────────────


class TestExtractBookmarks:
    def test_valid_bookmarks(self):
        html = (
            'Bookmarks : [{"AgendaItemId":101,"TimeStart":275697,"TimeEnd":650293},'
            '{"AgendaItemId":102,"TimeStart":650294,"TimeEnd":900000}]'
        )
        result = _extract_bookmarks(html)
        assert result[101] == {"TimeStart": 275697, "TimeEnd": 650293}
        assert result[102] == {"TimeStart": 650294, "TimeEnd": 900000}

    def test_no_bookmarks(self):
        assert _extract_bookmarks("<html>no bookmarks</html>") == {}

    def test_unquoted_keys_fallback(self):
        html = "Bookmarks : [{AgendaItemId:101,TimeStart:1000,TimeEnd:2000}]"
        result = _extract_bookmarks(html)
        assert result[101] == {"TimeStart": 1000, "TimeEnd": 2000}

    def test_duplicate_ids_merged(self):
        """When an item has multiple bookmark segments, keep earliest start and latest end."""
        html = (
            'Bookmarks : ['
            '{"AgendaItemId":18,"TimeStart":327729,"TimeEnd":327885},'
            '{"AgendaItemId":18,"TimeStart":329353,"TimeEnd":4780221}'
            ']'
        )
        result = _extract_bookmarks(html)
        assert result[18] == {"TimeStart": 327729, "TimeEnd": 4780221}


# ── _extract_votes (deferral bug — motion_text capture) ─────────────


class TestExtractVotes:
    def test_basic_carried(self):
        html = (
            '<div>SelectItem(200);'
            '<div class="MotionResult"><div>CARRIED UNANIMOUSLY</div></div>'
            '<div class="VoterVote"><div>Cllr A: Yes, Cllr B: Yes</div></div>'
            '<div class="MotionText RichText"><div>That the item be approved.</div></div>'
            '</div>'
        )
        result = _extract_votes(html)
        assert 200 in result
        assert result[200]["result"] == "CARRIED UNANIMOUSLY"
        assert result[200]["motion_text"] == "That the item be approved."
        assert result[200]["is_contested"] is False

    def test_carried_with_deferral_motion(self):
        html = (
            '<div>SelectItem(201);'
            '<div class="MotionResult"><div>CARRIED (8 to 3)</div></div>'
            '<div class="VoterVote"><div>...</div></div>'
            '<div class="MotionText RichText"><div>That the item be deferred to the next meeting.</div></div>'
            '</div>'
        )
        result = _extract_votes(html)
        assert "deferred" in result[201]["motion_text"]
        assert result[201]["is_contested"] is True

    def test_defeated(self):
        html = (
            '<div>SelectItem(202);'
            '<div class="MotionResult"><div>DEFEATED (4 to 7)</div></div>'
            '<div class="MotionText RichText"><div>That X be approved.</div></div>'
            '</div>'
        )
        result = _extract_votes(html)
        assert "DEFEATED" in result[202]["result"]
        assert result[202]["is_contested"] is True

    def test_no_motion_text(self):
        html = (
            '<div>SelectItem(203);'
            '<div class="MotionResult"><div>CARRIED</div></div>'
            '</div>'
        )
        result = _extract_votes(html)
        assert result[203]["motion_text"] == ""

    def test_no_votes_in_html(self):
        assert _extract_votes("<html>nothing</html>") == {}


# ── _extract_recommendations ─────────────────────────────────────────


class TestExtractRecommendations:
    def test_with_recommendation(self):
        html = (
            '<div>SelectItem(300);'
            '<div class="MotionText RichText"><div>That the report be <b>received</b>.</div></div>'
            '</div>'
        )
        result = _extract_recommendations(html)
        assert result[300] == "That the report be received."

    def test_no_recommendation(self):
        html = '<div>SelectItem(301);<div class="other">stuff</div></div>'
        result = _extract_recommendations(html)
        assert 301 not in result


# ── _propagate_timestamps ────────────────────────────────────────────


class TestPropagateTimestamps:
    def test_child_inherits_parent(self):
        items = [
            AgendaItem(item_id=1, title="Consent", content="", section_number="8.",
                       time_start_ms=50000, time_end_ms=60000),
            AgendaItem(item_id=2, title="Sub A", content="", section_number="8.1."),
            AgendaItem(item_id=3, title="Sub B", content="", section_number="8.2.1."),
        ]
        _propagate_timestamps(items)
        assert items[1].time_start_ms == 50000
        assert items[1].timestamp_inherited is True
        assert items[2].time_start_ms == 50000
        assert items[2].timestamp_inherited is True

    def test_own_timestamp_preserved(self):
        items = [
            AgendaItem(item_id=1, title="Parent", content="", section_number="8.",
                       time_start_ms=50000, time_end_ms=60000),
            AgendaItem(item_id=2, title="Child", content="", section_number="8.1.",
                       time_start_ms=99000),
        ]
        _propagate_timestamps(items)
        assert items[1].time_start_ms == 99000
        assert items[1].timestamp_inherited is False

    def test_no_ancestor(self):
        items = [
            AgendaItem(item_id=1, title="Orphan", content="", section_number="5.1."),
        ]
        _propagate_timestamps(items)
        assert items[0].time_start_ms is None
        assert items[0].timestamp_inherited is False


# ── _extract_minutes ─────────────────────────────────────────────────


class TestExtractMinutes:
    def test_parses_minutes_block(self):
        html = (
            '<div>SelectItem(500);'
            '<div class="AgendaItemMinutes RichText">'
            '<div>Director X presented the report and responded to questions '
            'related to <b>traffic volumes</b> and funding strategy.</div></div>'
            '</div>'
        )
        result = _extract_minutes(html)
        assert 500 in result
        assert "traffic volumes" in result[500]
        assert "funding strategy" in result[500]

    def test_empty_minutes(self):
        html = '<div>SelectItem(501);<div class="other">stuff</div></div>'
        result = _extract_minutes(html)
        assert 501 not in result

    def test_no_minutes_in_html(self):
        assert _extract_minutes("<html>nothing</html>") == {}


# ── AgendaItem.time_start_formatted ──────────────────────────────────


# ── _mark_brief_items ───────────────────────────────────────────────


class TestMarkBriefItems:
    """Items whose video bookmark covers only a trivial duration (e.g. ≤1 s)
    were never actually discussed and should be flagged the same as consent
    items so the UI shows "Not discussed".

    Reproduces the Mar 3 2026 SPC-Transportation meeting where several items
    had their own bookmark but the gap to the next item was ~1 second.
    """

    def test_brief_item_marked_as_inherited(self):
        """An item with a 1-second bookmark should be treated as not-discussed."""
        items = [
            AgendaItem(item_id=1, title="Brief item", content="",
                       section_number="3.1.",
                       time_start_ms=100000, time_end_ms=101000),  # 1 s
            AgendaItem(item_id=2, title="Next item", content="",
                       section_number="3.2.",
                       time_start_ms=101000, time_end_ms=500000),
        ]
        _mark_brief_items(items)
        assert items[0].timestamp_inherited is True
        assert items[1].timestamp_inherited is False

    def test_real_discussion_not_marked(self):
        """An item spanning several minutes should remain as discussed."""
        items = [
            AgendaItem(item_id=1, title="Long item", content="",
                       section_number="4.1.",
                       time_start_ms=100000, time_end_ms=400000),  # 5 min
        ]
        _mark_brief_items(items)
        assert items[0].timestamp_inherited is False

    def test_already_inherited_stays_inherited(self):
        """Items already marked inherited should stay that way."""
        items = [
            AgendaItem(item_id=1, title="Consent sub", content="",
                       section_number="8.1.",
                       time_start_ms=50000, time_end_ms=60000,
                       timestamp_inherited=True),
        ]
        _mark_brief_items(items)
        assert items[0].timestamp_inherited is True

    def test_no_end_timestamp_not_marked(self):
        """Items without time_end_ms cannot be evaluated; leave them alone."""
        items = [
            AgendaItem(item_id=1, title="No end", content="",
                       section_number="5.1.",
                       time_start_ms=100000, time_end_ms=None),
        ]
        _mark_brief_items(items)
        assert items[0].timestamp_inherited is False

    def test_borderline_duration(self):
        """An item just at the threshold should still be marked as brief."""
        items = [
            AgendaItem(item_id=1, title="Edge case", content="",
                       section_number="6.1.",
                       time_start_ms=100000, time_end_ms=160000),  # exactly 60 s
        ]
        _mark_brief_items(items)
        assert items[0].timestamp_inherited is True

    def test_just_above_threshold(self):
        """An item just over the threshold should NOT be marked."""
        items = [
            AgendaItem(item_id=1, title="Just over", content="",
                       section_number="6.2.",
                       time_start_ms=100000, time_end_ms=160001),  # 60.001 s
        ]
        _mark_brief_items(items)
        assert items[0].timestamp_inherited is False


# ── AgendaItem.time_start_formatted ──────────────────────────────────


class TestTimeStartFormatted:
    def test_none(self):
        item = AgendaItem(item_id=1, title="", content="", section_number="1.")
        assert item.time_start_formatted is None

    def test_minutes_seconds(self):
        item = AgendaItem(item_id=1, title="", content="", section_number="1.",
                          time_start_ms=275697)
        assert item.time_start_formatted == "4:35"

    def test_hours_minutes_seconds(self):
        item = AgendaItem(item_id=1, title="", content="", section_number="1.",
                          time_start_ms=3661000)
        assert item.time_start_formatted == "1:01:01"


# ── Meeting.is_cancelled ────────────────────────────────────────────


class TestMeetingIsCancelled:
    def test_defaults_to_false(self):
        m = Meeting(
            meeting_id="abc", title="Test", date="2026-01-01",
            start_time="", location="", has_video=False, has_agenda=False,
        )
        assert m.is_cancelled is False

    def test_cancelled_in_dict(self):
        m = Meeting(
            meeting_id="abc", title="Test", date="2026-01-01",
            start_time="", location="", has_video=False, has_agenda=False,
            is_cancelled=True,
        )
        d = m.to_dict()
        assert d["is_cancelled"] is True

    def test_not_cancelled_in_dict(self):
        m = Meeting(
            meeting_id="abc", title="Test", date="2026-01-01",
            start_time="", location="", has_video=False, has_agenda=False,
        )
        d = m.to_dict()
        assert d["is_cancelled"] is False


# ── _insert_recesses ────────────────────────────────────────────────


def _item(num, title, start_ms, end_ms, inherited=False):
    """Helper to create AgendaItem with timestamps."""
    return AgendaItem(
        item_id=0, title=title, content="",
        section_number=num,
        time_start_ms=start_ms, time_end_ms=end_ms,
        timestamp_inherited=inherited,
    )


class TestInsertRecesses:
    def test_detects_recess_in_gap(self):
        items = [
            _item("1.", "Call to Order", 0, 600_000),
            _item("2.", "Reports", 600_000, 3_600_000),
            # 2-hour gap (recess)
            _item("3.", "New Business", 10_800_000, 14_400_000),
        ]
        result = _insert_recesses(items)
        recesses = [i for i in result if i.title == "Recess"]
        assert len(recesses) == 1
        assert recesses[0].time_start_ms == 3_600_000
        assert recesses[0].time_end_ms == 10_800_000

    def test_no_recess_for_small_gap(self):
        items = [
            _item("1.", "Call to Order", 0, 600_000),
            # 3-minute gap - not a recess
            _item("2.", "Reports", 780_000, 1_200_000),
        ]
        result = _insert_recesses(items)
        recesses = [i for i in result if i.title == "Recess"]
        assert len(recesses) == 0

    def test_recess_ordered_between_items(self):
        items = [
            _item("1.", "Before", 0, 100_000),
            _item("2.", "After", 1_000_000, 1_500_000),
        ]
        result = _insert_recesses(items)
        titles = [i.title for i in result]
        assert titles == ["Before", "Recess", "After"]

    def test_multiple_recesses(self):
        items = [
            _item("1.", "A", 0, 100_000),
            _item("2.", "B", 1_000_000, 1_100_000),
            _item("3.", "C", 2_500_000, 2_600_000),
        ]
        result = _insert_recesses(items)
        recesses = [i for i in result if i.title == "Recess"]
        assert len(recesses) == 2

    def test_skips_inherited_items(self):
        items = [
            _item("1.", "Parent", 0, 600_000),
            _item("1.1", "Child", 0, 600_000, inherited=True),
            _item("2.", "Next", 1_500_000, 2_000_000),
        ]
        result = _insert_recesses(items)
        recesses = [i for i in result if i.title == "Recess"]
        assert len(recesses) == 1
        # Recess should be between Parent and Next
        assert recesses[0].time_start_ms == 600_000

    def test_no_items_returns_empty(self):
        assert _insert_recesses([]) == []

    def test_recess_has_is_recess_flag(self):
        items = [
            _item("1.", "Before", 0, 100_000),
            _item("2.", "After", 1_000_000, 1_500_000),
        ]
        result = _insert_recesses(items)
        recess = [i for i in result if i.title == "Recess"][0]
        d = recess.to_dict()
        assert d.get("is_recess") is True


# ── _extract_meeting_info ────────────────────────────────────────────


class TestExtractMeetingInfo:
    """A detail page has to say which meeting it is showing.

    Every page used to read "City Council Meeting", including the ones
    for committees that are not council.
    """

    HEADER = (
        "<HEADER class='AgendaHeader'>"
        "<H1 Id='AgendaHeaderTitle' class='AgendaHeaderTitle'>"
        "PUBLIC AGENDA<br/>MUNICIPAL HERITAGE ADVISORY COMMITTEE</H1>"
        "<DIV class='AgendaTimeContainer'>"
        "<SPAN><TIME datetime='2025-06-17 11:30'></TIME></SPAN>"
        "<SPAN><TIME datetime='13:30'></TIME></SPAN>"
        "</DIV></HEADER>"
    )

    def test_reads_the_body_from_the_agenda_header(self):
        name, _, _ = _extract_meeting_info(self.HEADER)
        assert name == "Municipal Heritage Advisory Committee"

    def test_drops_the_agenda_kind_line(self):
        """"PUBLIC AGENDA" is the kind of document, not the body."""
        name, _, _ = _extract_meeting_info(self.HEADER)
        assert "Public Agenda" not in name

    def _name(self, heading: str) -> str:
        return _extract_meeting_info(
            f"<h1 Id='AgendaHeaderTitle'>{heading}</h1>"
        )[0]

    def test_a_name_wrapped_across_lines_is_kept_whole(self):
        """The heading is hard-wrapped at the template's width.

        Keeping only the last line turned the transportation committee
        into "On Transportation" on twenty pages.
        """
        assert self._name(
            "PUBLIC AGENDA <br/>STANDING POLICY COMMITTEE<br/>ON TRANSPORTATION"
        ) == "Standing Policy Committee on Transportation"

    def test_a_name_wrapped_across_three_lines(self):
        assert self._name(
            "PUBLIC AGENDA<br/>STANDING POLICY COMMITTEE<br/>"
            "ON ENVIRONMENT, UTILITIES<br/>AND CORPORATE SERVICES"
        ) == "Standing Policy Committee on Environment, Utilities and Corporate Services"

    def test_a_revised_agenda_names_the_same_body(self):
        """Otherwise one committee appears under two names.

        Eleven transportation meetings read "Revised Public Agenda
        Standing Policy Committee on Transportation" while nine read the
        real name, splitting one body in the index.
        """
        assert self._name(
            "REVISED PUBLIC AGENDA<br/>STANDING POLICY COMMITTEE<br/>ON TRANSPORTATION"
        ) == self._name(
            "PUBLIC AGENDA<br/>STANDING POLICY COMMITTEE<br/>ON TRANSPORTATION"
        )

    def test_public_meeting_is_a_document_kind_line(self):
        assert self._name(
            "REVISED AGENDA<br/>PUBLIC MEETING<br/>STANDING POLICY COMMITTEE<br/>"
            "ON ENVIRONMENT, UTILITIES<br/>AND CORPORATE SERVICES"
        ) == "Standing Policy Committee on Environment, Utilities and Corporate Services"

    def test_the_name_stops_before_the_sittings_logistics(self):
        """A budget heading runs on into its dates and recess plan."""
        assert self._name(
            "AGENDA<br/>CITY COUNCIL - 2021 PRELIMINARY<br/>"
            "CORPORATE BUSINESS PLAN AND BUDGET<br/>"
            "December 2 and 3, 2020 at 1:00 p.m.<br/>"
            "[Recesses called at approximately 3 p.m., 5:30 p.m., and 8 p.m.]"
        ) == "City Council - 2021 Preliminary Corporate Business Plan and Budget"

    def test_a_year_in_the_name_is_not_mistaken_for_a_date(self):
        assert self._name("AGENDA<br/>CITY COUNCIL - 2021 PRELIMINARY BUDGET") == (
            "City Council - 2021 Preliminary Budget"
        )

    def test_a_body_whose_name_contains_meeting_survives(self):
        assert self._name("PUBLIC AGENDA<br/>PUBLIC HEARING MEETING OF CITY COUNCIL") == (
            "Public Hearing Meeting of City Council"
        )

    def test_minutes_is_also_a_document_kind(self):
        assert self._name("MINUTES<br/>BOARD OF POLICE COMMISSIONERS") == (
            "Board of Police Commissioners"
        )

    def test_a_heading_with_only_a_document_kind_names_nothing(self):
        assert self._name("PUBLIC AGENDA") == ""

    def test_a_body_named_like_a_document_kind_is_not_swallowed(self):
        """Only a line that is *exactly* the kind is dropped."""
        assert self._name("PUBLIC AGENDA<br/>AGENDA REVIEW COMMITTEE") == (
            "Agenda Review Committee"
        )

    def test_reads_the_start_date_and_time(self):
        _, date, start = _extract_meeting_info(self.HEADER)
        assert date == "2025-06-17"
        assert start == "11:30"

    def test_ignores_the_end_time_which_carries_no_date(self):
        """The second <time> is the end; matching it would lose the date."""
        _, date, start = _extract_meeting_info(
            "<TIME datetime='13:30'></TIME>" + self.HEADER
        )
        assert date == "2025-06-17"
        assert start == "11:30"

    def test_falls_back_to_the_page_title(self):
        html = "<html><head><title>\n\tCITY COUNCIL - June 17, 2025\n</title></head></html>"
        name, _, _ = _extract_meeting_info(html)
        assert name == "City Council"

    def test_page_title_fallback_drops_the_trailing_date(self):
        html = "<title>BOARD OF POLICE COMMISSIONERS - January 5, 2026</title>"
        name, _, _ = _extract_meeting_info(html)
        assert name == "Board of Police Commissioners"

    def test_unnamed_meeting_returns_empty_rather_than_a_guess(self):
        """Naming the wrong body is worse than naming none."""
        name, date, start = _extract_meeting_info("<html><body>nothing</body></html>")
        assert (name, date, start) == ("", "", "")

    def test_date_without_a_time_still_reads(self):
        _, date, start = _extract_meeting_info("<TIME datetime='2025-06-17'></TIME>")
        assert date == "2025-06-17"
        assert start == ""
