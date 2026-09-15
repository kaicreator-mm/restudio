"""Contract tests — lock the 'text mandatory, timing optional' invariant."""

from __future__ import annotations

from restudio.contracts.segment import Segment, SourceKind, Transcript


def test_text_is_mandatory_timing_optional():
    s = Segment(id="seg_0", text="hello")
    assert s.text == "hello"
    assert s.has_timing is False
    assert s.duration_ms is None


def test_timed_segment():
    s = Segment(id="seg_0", text="hi", start_ms=1000, end_ms=3500)
    assert s.has_timing is True
    assert s.duration_ms == 2500


def test_text_source_is_untimed():
    t = Transcript(source_kind=SourceKind.TEXT, segments=[Segment(id="s", text="x")])
    assert t.is_timed is False


def test_video_source_is_timed():
    t = Transcript(source_kind=SourceKind.VIDEO, segments=[])
    assert t.is_timed is True
