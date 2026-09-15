"""Tests for the dubbed_video T2X provider."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from restudio.contracts.segment import Segment, SourceKind, Transcript
from restudio.providers.t2x.dubbed_video import DubbedVideoT2X

import os


def test_build_ass_uses_variant(tmp_path):
    transcript = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[
            Segment(id="s0", text="hello", start_ms=0, end_ms=1000, meta={"source_text": "你好"}),
        ],
    )
    path = DubbedVideoT2X._build_ass(transcript, str(tmp_path), variant="zh-CN")
    assert os.path.exists(path)


def test_dubbed_video_requires_timed_transcript():
    provider = DubbedVideoT2X()
    untimed = Transcript(source_kind=SourceKind.TEXT, segments=[])
    with pytest.raises(ValueError, match="time-based"):
        provider.generate(untimed, None, None, {}, "/tmp", lambda *_: None)


def _make_tts_and_aligner(mock_tts_factory, mock_aligner_factory):
    fake_tts = MagicMock()

    def side_effect(text, out_wav, **kwargs):
        Path(out_wav).write_bytes(b"RIFF\x00\x00\x00\x00WAVE")

    fake_tts.synthesize.side_effect = side_effect
    mock_tts_factory.return_value = fake_tts

    fake_aligner = MagicMock()
    fake_aligner.fit = MagicMock(return_value=("aligned.wav", True))
    mock_aligner_factory.return_value = fake_aligner
    return fake_tts


def _run_creates_output_file(argv, *args, **kwargs):
    """Emulate ffmpeg: create the output file (last argv element)."""
    out = argv[-1]
    if isinstance(out, str):
        parent = os.path.dirname(out)
        if parent:
            os.makedirs(parent, exist_ok=True)
        Path(out).write_bytes(b"RIFF\x00\x00\x00\x00WAVE")


@patch("restudio.providers.t2x.dubbed_video.DubbedVideoT2X._audio_duration_ms")
@patch("restudio.providers.t2x.dubbed_video._run")
@patch("restudio.providers.t2x.dubbed_video.mix")
@patch("restudio.providers.t2x.dubbed_video.compose")
@patch("restudio.providers.t2x.dubbed_video.DubbedVideoT2X._resolve_tts_adapter")
@patch("restudio.providers.t2x.dubbed_video.get_time_stretch_adapter")
def test_dubbed_video_pipeline_smoke(
    mock_aligner_factory, mock_tts_factory, mock_compose, mock_mix, mock_run, mock_duration, tmp_path: Path
):
    mock_duration.return_value = 500  # each clip is 500ms, fits in slot
    # Create a tiny dummy source media file (content doesn't matter, ffmpeg is mocked).
    source_media = str(tmp_path / "source.mp4")
    Path(source_media).write_bytes(b"fake")

    fake_tts = _make_tts_and_aligner(mock_tts_factory, mock_aligner_factory)
    mock_run.side_effect = _run_creates_output_file

    # The separated accompaniment EXISTS (A1: X2T workdir keeps it alive).
    accompaniment = tmp_path / "accompaniment.wav"
    accompaniment.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")

    transcript = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[
            Segment(id="s0", text="hello world", start_ms=0, end_ms=1200),
            Segment(id="s1", text="second", start_ms=1500, end_ms=2500),
        ],
        meta={"accompaniment_path": str(accompaniment)},
    )

    provider = DubbedVideoT2X()
    provider.generate(
        transcript,
        source_media,
        prompt=None,
        params={"voice_clone": False, "burn_ass": False, "tts_backend": "remote"},
        workdir=str(tmp_path / "work"),
        on_progress=lambda *_: None,
    )

    assert fake_tts.synthesize.call_count == 2
    assert mock_mix.called
    # The REAL accompaniment is what gets mixed (not the original source audio).
    assert mock_mix.call_args.args[1] == str(accompaniment)
    assert mock_compose.called


@patch("restudio.providers.t2x.dubbed_video.DubbedVideoT2X._audio_duration_ms")
@patch("restudio.providers.t2x.dubbed_video._run")
@patch("restudio.providers.t2x.dubbed_video.mix")
@patch("restudio.providers.t2x.dubbed_video.compose")
@patch("restudio.providers.t2x.dubbed_video.DubbedVideoT2X._resolve_tts_adapter")
@patch("restudio.providers.t2x.dubbed_video.get_time_stretch_adapter")
def test_dubbed_video_missing_bgm_default_is_silent(
    mock_aligner_factory, mock_tts_factory, mock_compose, mock_mix, mock_run, mock_duration, tmp_path: Path
):
    """A4: with a dangling accompaniment path, the default 'silent' policy keeps
    only the vocal track — it must NOT silently mix the (original-speech) source
    audio, and it must warn the user."""
    mock_duration.return_value = 500
    source_media = str(tmp_path / "source.mp4")
    Path(source_media).write_bytes(b"fake")

    _make_tts_and_aligner(mock_tts_factory, mock_aligner_factory)
    mock_run.side_effect = _run_creates_output_file

    transcript = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[Segment(id="s0", text="hello", start_ms=0, end_ms=1200)],
        meta={"accompaniment_path": str(tmp_path / "gone.wav")},  # does not exist
    )

    messages: list[str] = []
    DubbedVideoT2X().generate(
        transcript,
        source_media,
        prompt=None,
        params={"voice_clone": False, "burn_ass": False, "tts_backend": "remote"},
        workdir=str(tmp_path / "work"),
        on_progress=lambda msg, frac: messages.append(msg),
    )

    assert not mock_mix.called, "silent policy must not mix any background"
    # Mixed track is a plain copy of the vocal track.
    mixed = tmp_path / "work" / "mixed.wav"
    vocal = tmp_path / "work" / "vocal_track.wav"
    assert mixed.exists() and vocal.exists()
    assert mixed.read_bytes() == vocal.read_bytes()
    # No original-audio extraction happened.
    assert not (tmp_path / "work" / "original_audio.wav").exists()
    assert any("WARNING" in m and "accompaniment" in m for m in messages)


@patch("restudio.providers.t2x.dubbed_video.DubbedVideoT2X._audio_duration_ms")
@patch("restudio.providers.t2x.dubbed_video._run")
@patch("restudio.providers.t2x.dubbed_video.mix")
@patch("restudio.providers.t2x.dubbed_video.compose")
@patch("restudio.providers.t2x.dubbed_video.DubbedVideoT2X._resolve_tts_adapter")
@patch("restudio.providers.t2x.dubbed_video.get_time_stretch_adapter")
def test_dubbed_video_missing_bgm_original_is_opt_in(
    mock_aligner_factory, mock_tts_factory, mock_compose, mock_mix, mock_run, mock_duration, tmp_path: Path
):
    """A4: on_missing_bgm='original' restores the legacy behavior (mix source
    audio) but warns that it contains the original speech."""
    mock_duration.return_value = 500
    source_media = str(tmp_path / "source.mp4")
    Path(source_media).write_bytes(b"fake")

    _make_tts_and_aligner(mock_tts_factory, mock_aligner_factory)
    mock_run.side_effect = _run_creates_output_file

    transcript = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[Segment(id="s0", text="hello", start_ms=0, end_ms=1200)],
    )  # no accompaniment_path at all

    messages: list[str] = []
    DubbedVideoT2X().generate(
        transcript,
        source_media,
        prompt=None,
        params={
            "voice_clone": False,
            "burn_ass": False,
            "tts_backend": "remote",
            "on_missing_bgm": "original",
        },
        workdir=str(tmp_path / "work"),
        on_progress=lambda msg, frac: messages.append(msg),
    )

    assert mock_mix.called, "original policy mixes the extracted source audio"
    original_audio = tmp_path / "work" / "original_audio.wav"
    assert original_audio.exists()
    assert mock_mix.call_args.args[1] == str(original_audio)
    assert any("WARNING" in m and "ORIGINAL" in m for m in messages)
