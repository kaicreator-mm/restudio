"""Tests for the D4 subtitle conventions: line wrapping + CPS diagnostics."""

from __future__ import annotations

from pathlib import Path

from restudio.contracts.segment import Segment, SourceKind, Transcript
from restudio.providers.t2x import _ass
from restudio.providers.t2x.ass_karaoke import AssKaraokeT2X
from restudio.providers.t2x.subtitle import SubtitleT2X


def _timed_transcript() -> Transcript:
    return Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[
            Segment(id="s0", text="hello world foo bar", start_ms=0, end_ms=1000),
            Segment(id="s1", text="short", start_ms=1000, end_ms=2000),
        ],
    )


# ------------------------------------------------------------------ wrap_text


def test_wrap_text_disabled_or_unneeded():
    assert _ass.wrap_text("short line", 0) == "short line"
    assert _ass.wrap_text("short", 20) == "short"


def test_wrap_text_wraps_at_word_boundaries():
    out = _ass.wrap_text("hello world foo bar", 11)
    lines = out.split("\n")
    assert all(len(line) <= 11 for line in lines)
    assert "".join(lines).replace(" ", "") == "helloworldfoobar"
    assert lines == ["hello world", "foo bar"]


def test_wrap_text_hard_splits_cjk_runs():
    text = "这是一个很长的没有空格的中文句子"  # 17 chars, no spaces
    out = _ass.wrap_text(text, 10)
    lines = out.split("\n")
    assert all(len(line) <= 10 for line in lines)
    assert "".join(lines) == text


def test_wrap_text_normalizes_existing_newlines():
    assert _ass.wrap_text("a\nb", 0) == "a\nb"  # disabled keeps text as-is
    out = _ass.wrap_text("aaa\nbbb ccc", 7)
    assert all(len(line) <= 7 for line in out.split("\n"))


# ------------------------------------------------------- flag_cps_overflows


def test_flag_cps_disabled_by_default():
    t = _timed_transcript()
    assert _ass.flag_cps_overflows(t.segments, 0) == 0
    assert all("cps_overflow" not in s.meta for s in t.segments)


def test_flag_cps_marks_only_offenders():
    t = _timed_transcript()
    # s0: 19 chars / 1s = 19 cps; s1: 5 chars / 1s = 5 cps.
    flagged = _ass.flag_cps_overflows(t.segments, 10)
    assert flagged == 1
    assert t.segments[0].meta["cps_overflow"]["cps"] == 19.0
    assert t.segments[0].meta["cps_overflow"]["max_cps"] == 10.0
    assert "cps_overflow" not in t.segments[1].meta
    # Text and timing untouched.
    assert t.segments[0].text == "hello world foo bar"


def test_flag_cps_uses_variant_text():
    seg = Segment(
        id="s0", text="hi", start_ms=0, end_ms=1000,
        meta={"text_my": "မ" * 30},  # 30 chars in 1s
    )
    assert _ass.flag_cps_overflows([seg], 10, variant="my") == 1
    assert _ass.flag_cps_overflows([Segment(id="s0", text="hi", start_ms=0, end_ms=1000)], 10) == 0


def test_flag_cps_skips_untimed():
    seg = Segment(id="s0", text="x" * 100)
    assert _ass.flag_cps_overflows([seg], 1) == 0


# ------------------------------------------------------------ subtitle (srt)


def test_subtitle_defaults_unchanged(tmp_path):
    """0-defaults keep legacy output byte-compatible."""
    t = _timed_transcript()
    path = SubtitleT2X().generate(
        t, None, None, {"bilingual": False}, str(tmp_path), lambda *_: None
    )
    content = Path(path).read_text(encoding="utf-8")
    assert "hello world foo bar" in content
    assert all("cps_overflow" not in s.meta for s in t.segments)


def test_subtitle_wraps_long_lines(tmp_path):
    t = _timed_transcript()
    path = SubtitleT2X().generate(
        t, None, None,
        {"bilingual": False, "max_chars_per_line": 11},
        str(tmp_path), lambda *_: None,
    )
    content = Path(path).read_text(encoding="utf-8")
    assert "hello world\nfoo bar" in content  # wrapped inside the cue


def test_subtitle_flags_cps_and_warns(tmp_path):
    t = _timed_transcript()
    messages: list[str] = []
    SubtitleT2X().generate(
        t, None, None,
        {"bilingual": False, "max_cps": 10},
        str(tmp_path), lambda msg, frac: messages.append(msg),
    )
    assert t.segments[0].meta["cps_overflow"]["cps"] == 19.0
    assert any("WARNING" in m and "max_cps=10" in m for m in messages)


# --------------------------------------------------------------- ass outputs


def test_ass_karaoke_flags_cps(tmp_path):
    t = _timed_transcript()
    messages: list[str] = []
    AssKaraokeT2X().generate(
        t, None, None,
        {"bilingual": False, "karaoke": False, "max_cps": 10},
        str(tmp_path), lambda msg, frac: messages.append(msg),
    )
    assert t.segments[0].meta["cps_overflow"]["cps"] == 19.0
    assert any("WARNING" in m for m in messages)


def test_ass_dialogue_wraps_plain_lines():
    seg = Segment(id="s0", text="hello world foo bar", start_ms=0, end_ms=1000)
    line = _ass.build_ass_dialogue(seg, max_chars_per_line=11)
    assert "hello world\\Nfoo bar" in line


def test_ass_dialogue_karaoke_lines_not_wrapped():
    """Wrapping a karaoke tag sequence would break highlighting."""
    seg = Segment(
        id="s0", text="hello world foo bar", start_ms=0, end_ms=1000,
        meta={"word_timestamps": [
            [0, 250, "hello"], [250, 500, "world"], [500, 750, "foo"], [750, 1000, "bar"],
        ]},
    )
    line = _ass.build_ass_dialogue(seg, karaoke=True, max_chars_per_line=11)
    assert "\\N" not in line.split(",,")[-1]
    assert "{\\k" in line
