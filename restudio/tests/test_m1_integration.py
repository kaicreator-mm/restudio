"""M1 integration test: real-ish video in -> bilingual SRT out.

This test exercises the full provider chain (faster_whisper X2T + llm T2T +
subtitle T2X). Heavy dependencies are mocked so the test runs without local
models. The input media path is a dummy file because extract_audio is not
exercised when ASR is mocked as remote.
"""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import MagicMock, patch


from restudio.contracts.segment import Segment, SourceKind, Transcript
from restudio.media.llm import MockLLMAdapter
from restudio.providers.t2t.llm import LLMT2T
from restudio.providers.t2x.subtitle import SubtitleT2X
from restudio.providers.x2t.faster_whisper import FasterWhisperX2T


@patch("restudio.providers.x2t.faster_whisper.extract_audio")
@patch("restudio.providers.x2t.faster_whisper.get_asr_adapter")
@patch("restudio.providers.t2t.llm.get_llm_adapter")
def test_m1_pipeline_bilingual_srt(mock_get_llm, mock_get_asr, mock_extract, tmp_path: Path):
    dummy_video = str(tmp_path / "dummy.mp4")
    dummy_audio = str(tmp_path / "audio.wav")
    Path(dummy_video).write_bytes(b"fake video bytes")
    Path(dummy_audio).write_bytes(b"fake audio bytes")
    mock_extract.return_value = dummy_audio

    # Arrange: fake ASR output.
    fake_asr = MagicMock()
    fake_asr.transcribe.return_value = Transcript(
        source_kind=SourceKind.AUDIO,
        segments=[
            Segment(id="s0", text="hello world", start_ms=0, end_ms=1000),
            Segment(id="s1", text="second sentence", start_ms=1200, end_ms=2200),
        ],
    )
    mock_get_asr.return_value = fake_asr

    # Arrange: fake LLM response that translates and keeps source_text.
    mock_get_llm.return_value = MockLLMAdapter(
        responses=['[{"id": "s0", "text": "你好世界"}, {"id": "s1", "text": "第二句话"}]']
    )

    # Act: X2T
    x2t = FasterWhisperX2T()
    transcript = x2t.transcribe(
        dummy_video,
        SourceKind.VIDEO,
        {"backend": "remote", "separate_bgm": False, "vad_silence_protect": False, "diarization": False},
        on_progress=lambda *_: None,
    )
    assert transcript.is_timed
    assert len(transcript.segments) == 2

    # Act: T2T
    t2t = LLMT2T()
    translated = t2t.process(
        transcript,
        prompt="Translate to Chinese.",
        params={"model": "fake", "target_lang": "zh-CN"},
        glossary_terms=None,
        on_progress=lambda *_: None,
    )
    assert translated.segments[0].meta.get("source_text") == "hello world"
    assert translated.segments[0].text == "你好世界"

    # Act: T2X subtitle
    sub = SubtitleT2X()
    srt_path = sub.generate(
        translated,
        source_media=dummy_video,
        prompt=None,
        params={"bilingual": True},
        workdir=str(tmp_path),
        on_progress=lambda *_: None,
    )

    # Assert
    assert os.path.exists(srt_path)
    content = Path(srt_path).read_text(encoding="utf-8")
    assert "hello world" in content
    assert "你好世界" in content
    assert "second sentence" in content
    assert "第二句话" in content
