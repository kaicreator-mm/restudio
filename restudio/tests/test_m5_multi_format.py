"""M5 multi-format re-generation tests."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch


from restudio.contracts.segment import Segment, SourceKind, Transcript
from restudio.media.llm import MockLLMAdapter
from restudio.providers.t2x.blog import BlogT2X
from restudio.providers.t2x.chapters import ChaptersT2X
from restudio.providers.t2x.subtitle import SubtitleT2X


def test_chapters_t2x_reads_chapter_title():
    transcript = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[
            Segment(id="s0", text="intro", start_ms=0, end_ms=1000, meta={"chapter_title": "Intro"}),
            Segment(id="s1", text="main", start_ms=1200, end_ms=5000, meta={"chapter_title": "Main Topic"}),
        ],
    )
    provider = ChaptersT2X()
    path = provider.generate(transcript, None, None, {}, "/tmp", lambda *_: None)
    content = Path(path).read_text(encoding="utf-8")
    assert "Intro" in content
    assert "Main Topic" in content


@patch("restudio.providers.t2x.blog.get_llm_adapter")
def test_blog_format_presets(mock_get_adapter, tmp_path: Path):
    mock_get_adapter.return_value = MockLLMAdapter(responses=["# Blog\n"])

    transcript = Transcript(source_kind=SourceKind.TEXT, segments=[Segment(id="s0", text="hello")])
    provider = BlogT2X()

    for fmt in ("blog", "show_notes", "highlights"):
        path = provider.generate(
            transcript, None, None, {"llm_backend": "mock", "format": fmt}, str(tmp_path), lambda *_: None
        )
        assert os.path.exists(path)


def test_subtitle_and_chapters_do_not_require_llm():
    transcript = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[Segment(id="s0", text="hello", start_ms=0, end_ms=1000, meta={"source_text": "你好"})],
    )
    sub = SubtitleT2X()
    srt = sub.generate(transcript, None, None, {"bilingual": True}, "/tmp", lambda *_: None)
    assert srt.endswith(".srt")

    ch = ChaptersT2X()
    txt = ch.generate(transcript, None, None, {}, "/tmp", lambda *_: None)
    assert txt.endswith(".txt")
