"""Tests for new T2X outputs: ASS karaoke, show notes, highlights."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

from restudio.contracts.segment import Segment, SourceKind, Transcript
from restudio.media.llm import MockLLMAdapter
from restudio.providers.t2x._ass import build_ass_dialogue, build_ass_file, karaoke_text
from restudio.providers.t2x.ass_karaoke import AssKaraokeT2X
from restudio.providers.t2x.highlights import HighlightsT2X
from restudio.providers.t2x.show_notes import ShowNotesT2X


# ---- _ass helpers -----------------------------------------------------------

def test_karaoke_text_output():
    words = [(0, 500, "hello"), (600, 1000, "world")]
    result = karaoke_text(words, 0, 1000, "bonjour monde")
    assert "bonjour" in result
    assert "monde" in result
    assert "{\\k" in result


def test_karaoke_text_more_tokens_than_words():
    words = [(0, 500, "a"), (500, 1000, "b")]
    result = karaoke_text(words, 0, 1000, "one two three four")
    assert "one" in result
    assert "four" in result


def test_ass_build_file(tmp_path):
    transcript = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[
            Segment(id="s0", text="hello world", start_ms=0, end_ms=1000,
                    meta={"source_text": "你好世界"}),
        ],
    )
    path = build_ass_file(transcript, str(tmp_path), bilingual=True, karaoke=True)
    content = Path(path).read_text(encoding="utf-8")
    assert "[Events]" in content
    assert "hello world" in content


# ---- AssKaraokeT2X ----------------------------------------------------------

def test_ass_karaoke_provider(tmp_path):
    transcript = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[Segment(id="s0", text="hello", start_ms=0, end_ms=1000)],
    )
    provider = AssKaraokeT2X()
    path = provider.generate(transcript, None, None, {"bilingual": True, "karaoke": True},
                             str(tmp_path), lambda *_: None)
    assert os.path.exists(path)
    assert path.endswith(".ass")


def test_ass_karaoke_requires_timing():
    transcript = Transcript(source_kind=SourceKind.TEXT, segments=[Segment(id="s0", text="hi")])
    provider = AssKaraokeT2X()
    import pytest
    with pytest.raises(ValueError, match="time-based"):
        provider.generate(transcript, None, None, {}, "/tmp", lambda *_: None)


# ---- ShowNotes / Highlights -------------------------------------------------

@patch("restudio.providers.t2x.show_notes.get_llm_adapter")
@patch("restudio.providers.t2x.highlights.get_llm_adapter")
def test_show_notes_and_highlights(mock_hl_adapter, mock_sn_adapter, tmp_path):
    mock_sn_adapter.return_value = MockLLMAdapter(responses=["# Show Notes\n"])
    mock_hl_adapter.return_value = MockLLMAdapter(responses=["* Highlight 1\n"])

    transcript = Transcript(source_kind=SourceKind.TEXT, segments=[Segment(id="s0", text="hello")])

    sn = ShowNotesT2X()
    sn_path = sn.generate(transcript, None, None, {"llm_backend": "mock"},
                          str(tmp_path), lambda *_: None)
    assert os.path.exists(sn_path)
    assert "show_notes" in sn_path

    hl = HighlightsT2X()
    hl_path = hl.generate(transcript, None, None, {"llm_backend": "mock"},
                          str(tmp_path / "hl"), lambda *_: None)
    assert os.path.exists(hl_path)
    assert "highlights" in hl_path


# ---- build_ass_dialogue edge cases -----------------------------------------

def test_dialogue_no_timing():
    seg = Segment(id="s0", text="no timing")
    assert build_ass_dialogue(seg) is None


def test_dialogue_with_karaoke_no_words():
    seg = Segment(id="s0", text="text", start_ms=0, end_ms=1000)
    line = build_ass_dialogue(seg, karaoke=True)
    assert "Dialogue:" in line
    assert "text" in line
