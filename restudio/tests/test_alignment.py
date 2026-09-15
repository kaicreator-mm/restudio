"""Tests for the word-level alignment layer (D3)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from restudio.contracts.segment import Segment, SourceKind, Transcript
from restudio.media.alignment import (
    LocalAlignStub,
    RemoteAlignClient,
    distribute_words_to_segments,
    get_align_adapter,
)


def _segs() -> list[Segment]:
    return [
        Segment(id="s0", text="Hello world.", start_ms=0, end_ms=1500),
        Segment(id="s1", text="Nice day", start_ms=2000, end_ms=3000),
    ]


# --------------------------------------------------------------- distribution


def test_distribute_words_happy_path():
    words = [
        (0, 400, "Hello"),
        (450, 900, "world."),
        (2000, 2400, "Nice"),
        (2400, 3000, "day"),
    ]
    out = distribute_words_to_segments(_segs(), words)
    assert out is not None
    assert out[0].meta["word_timestamps"] == [[0, 400, "Hello"], [450, 900, "world."]]
    assert out[1].meta["word_timestamps"] == [[2000, 2400, "Nice"], [2400, 3000, "day"]]
    # Text and boundaries are never altered.
    assert out[0].text == "Hello world." and out[0].start_ms == 0
    # Input segments are untouched (copies).
    assert "word_timestamps" not in _segs()[0].meta


def test_distribute_words_is_case_and_punctuation_insensitive():
    segs = [Segment(id="s0", text="HELLO, world!", start_ms=0, end_ms=1000)]
    words = [(0, 300, "hello"), (300, 700, "world")]
    out = distribute_words_to_segments(segs, words)
    assert out is not None
    assert len(out[0].meta["word_timestamps"]) == 2


def test_distribute_words_skips_punctuation_tokens():
    segs = [Segment(id="s0", text="Hello world", start_ms=0, end_ms=1000)]
    words = [(0, 300, "Hello"), (300, 350, ","), (350, 700, "world")]
    out = distribute_words_to_segments(segs, words)
    assert out is not None
    assert [w[2] for w in out[0].meta["word_timestamps"]] == ["Hello", "world"]


def test_distribute_words_divergence_returns_none():
    segs = [Segment(id="s0", text="Completely different text", start_ms=0, end_ms=1000)]
    words = [(0, 300, "Hello"), (300, 700, "world")]
    assert distribute_words_to_segments(segs, words) is None


def test_distribute_words_runs_out_returns_none():
    segs = [Segment(id="s0", text="Hello world again", start_ms=0, end_ms=1000)]
    words = [(0, 300, "Hello")]
    assert distribute_words_to_segments(segs, words) is None


def test_distribute_words_empty_segment_passthrough():
    segs = [
        Segment(id="s0", text="…", start_ms=0, end_ms=500),  # no alnum content
        Segment(id="s1", text="Hi", start_ms=600, end_ms=900),
    ]
    out = distribute_words_to_segments(segs, [(600, 900, "Hi")])
    assert out is not None
    assert "word_timestamps" not in out[0].meta
    assert out[1].meta["word_timestamps"] == [[600, 900, "Hi"]]


# ------------------------------------------------------------------- adapters


def test_local_stub_raises_friendly_error():
    with pytest.raises(RuntimeError, match="RESTUDIO_ALIGN_API_URL"):
        LocalAlignStub().align("/tmp/a.wav", "text")


def test_factory():
    assert isinstance(get_align_adapter("remote"), RemoteAlignClient)
    assert isinstance(get_align_adapter("auto"), RemoteAlignClient)
    assert isinstance(get_align_adapter("local"), LocalAlignStub)
    with pytest.raises(ValueError, match="Unknown align backend"):
        get_align_adapter("nope")


def test_remote_client_requires_base_url(monkeypatch):
    monkeypatch.setattr("restudio.media.alignment.settings.align_api_url", "")
    with pytest.raises(RuntimeError, match="RESTUDIO_ALIGN_API_URL"):
        RemoteAlignClient().align("/tmp/a.wav", "text")


@patch("restudio.media.alignment.httpx.post")
def test_remote_client_parses_words_and_posts_contract(mock_post, tmp_path):
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"RIFF")

    resp = MagicMock()
    resp.json.return_value = {
        "words": [
            {"text": "Hello", "start": 0.0, "end": 0.4},
            {"text": "world", "start": 0.45, "end": 0.9},
        ]
    }
    mock_post.return_value = resp

    client = RemoteAlignClient(base_url="http://gpu:8000", api_key="k")
    words = client.align(str(audio), "Hello world", language="English")

    assert words == [(0, 400, "Hello"), (450, 900, "world")]
    url = mock_post.call_args.args[0]
    assert url == "http://gpu:8000/align"
    assert mock_post.call_args.kwargs["data"]["transcript"] == "Hello world"
    assert mock_post.call_args.kwargs["data"]["language"] == "English"
    assert mock_post.call_args.kwargs["headers"]["Authorization"] == "Bearer k"


@patch("restudio.media.alignment.httpx.post")
def test_remote_client_accepts_engine_raw_keys(mock_post, tmp_path):
    """Tolerate the engine's raw start_time/end_time keys too."""
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"RIFF")

    resp = MagicMock()
    resp.json.return_value = {
        "words": [{"text": "hi", "start_time": 1.2, "end_time": 1.5}]
    }
    mock_post.return_value = resp

    words = RemoteAlignClient(base_url="http://x").align(str(audio), "hi")
    assert words == [(1200, 1500, "hi")]


# ----------------------------------------------------- faster_whisper wiring


class _FakeASR:
    def transcribe(self, audio_path, language, on_progress, **kw):
        return Transcript(
            source_kind=SourceKind.AUDIO,
            segments=[
                Segment(id="s0", text="Hello world.", start_ms=0, end_ms=1500),
                Segment(id="s1", text="Nice day", start_ms=2000, end_ms=3000),
            ],
        )


class _FakeAligner:
    def align(self, audio_path, transcript, language=None):
        return [
            (0, 400, "Hello"),
            (450, 900, "world."),
            (2000, 2400, "Nice"),
            (2400, 3000, "day"),
        ]


def _patch_x2t(monkeypatch, tmp_path):
    import restudio.providers.x2t.faster_whisper as fw

    audio = tmp_path / "in.wav"
    audio.write_bytes(b"RIFF")
    monkeypatch.setattr(fw, "get_asr_adapter", lambda backend, **kw: _FakeASR())
    # Keep the optional enhancers out of the picture.
    monkeypatch.setattr(fw, "get_separator", lambda backend, **kw: (_ for _ in ()).throw(RuntimeError("skip")))
    monkeypatch.setattr(fw, "get_vad_adapter", lambda backend, **kw: (_ for _ in ()).throw(RuntimeError("skip")))
    monkeypatch.setattr(fw, "get_diarizer", lambda backend, **kw: (_ for _ in ()).throw(RuntimeError("skip")))
    return fw, str(audio)


def test_faster_whisper_align_backend_enriches_word_timestamps(monkeypatch, tmp_path):
    fw, audio = _patch_x2t(monkeypatch, tmp_path)
    monkeypatch.setattr(fw, "get_align_adapter", lambda backend, **kw: _FakeAligner())

    messages: list[str] = []
    transcript = fw.FasterWhisperX2T().transcribe(
        audio, SourceKind.AUDIO,
        {"separate_bgm": False, "vad_silence_protect": False, "align_backend": "remote"},
        lambda msg, frac: messages.append(msg),
    )
    assert transcript.segments[0].meta["word_timestamps"] == [[0, 400, "Hello"], [450, 900, "world."]]
    assert transcript.segments[1].meta["word_timestamps"] == [[2000, 2400, "Nice"], [2400, 3000, "day"]]


def test_faster_whisper_align_off_by_default(monkeypatch, tmp_path):
    fw, audio = _patch_x2t(monkeypatch, tmp_path)

    called = []
    monkeypatch.setattr(
        fw, "get_align_adapter", lambda backend, **kw: called.append(backend) or _FakeAligner()
    )

    transcript = fw.FasterWhisperX2T().transcribe(
        audio, SourceKind.AUDIO,
        {"separate_bgm": False, "vad_silence_protect": False},
        lambda msg, frac: None,
    )
    assert called == []
    assert "word_timestamps" not in transcript.segments[0].meta


def test_faster_whisper_align_failure_warns_only(monkeypatch, tmp_path):
    fw, audio = _patch_x2t(monkeypatch, tmp_path)

    class _BrokenAligner:
        def align(self, audio_path, transcript, language=None):
            raise RuntimeError("gpu node down")

    monkeypatch.setattr(fw, "get_align_adapter", lambda backend, **kw: _BrokenAligner())

    messages: list[str] = []
    transcript = fw.FasterWhisperX2T().transcribe(
        audio, SourceKind.AUDIO,
        {"separate_bgm": False, "vad_silence_protect": False, "align_backend": "remote"},
        lambda msg, frac: messages.append(msg),
    )
    # Original segments survive; warning surfaced.
    assert len(transcript.segments) == 2
    assert any("WARNING" in m and "alignment failed" in m for m in messages)


def test_faster_whisper_align_mismatch_warns_only(monkeypatch, tmp_path):
    fw, audio = _patch_x2t(monkeypatch, tmp_path)

    class _WrongAligner:
        def align(self, audio_path, transcript, language=None):
            return [(0, 100, "totally"), (100, 200, "unrelated")]

    monkeypatch.setattr(fw, "get_align_adapter", lambda backend, **kw: _WrongAligner())

    messages: list[str] = []
    transcript = fw.FasterWhisperX2T().transcribe(
        audio, SourceKind.AUDIO,
        {"separate_bgm": False, "vad_silence_protect": False, "align_backend": "remote"},
        lambda msg, frac: messages.append(msg),
    )
    assert "word_timestamps" not in transcript.segments[0].meta
    assert any("does not match" in m for m in messages)
