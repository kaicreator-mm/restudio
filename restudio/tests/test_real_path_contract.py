"""Real-path contract test: video -> X2T(faster_whisper) -> T2T -> T2X(dubbed_video).

A5: this is the regression gate for the "real video -> dubbed video" closed loop,
driven through the REAL orchestrator/providers with the heavy media adapters
(separation / ASR / VAD / TTS / ffmpeg) replaced by fakes patched into the
provider namespaces. It locks the Phase-A fixes end-to-end:

- A1: the separated accompaniment is written into the project's persistent X2T
  workdir (``projects/<pid>/x2t/``) and is STILL THERE when T2X mixes it.
- A3: VAD silence anchors travel as ``meta["silence_anchors"]`` metadata only —
  segments are not split and no text is duplicated.
- A4: dubbed_video mixes the real accompaniment when it exists.

If you change any X2T/T2X provider, keep this file green.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from restudio.contracts.pipeline import (
    InputSpec,
    PipelineConfig,
    T2TNodeConfig,
    T2XOutputConfig,
    X2TConfig,
)
from restudio.contracts.segment import Segment, SourceKind, Transcript
from restudio.pipeline.events import EventType
from restudio.providers.t2x.dubbed_video import DubbedVideoT2X
from restudio.providers.x2t import faster_whisper as fw_mod
from restudio.providers.t2x import dubbed_video as dv_mod


# --- fakes for the X2T media layer ------------------------------------------------


class FakeSeparator:
    def __init__(self):
        self.calls: list[tuple[str, str]] = []

    def separate(self, audio_wav: str, out_dir: str) -> tuple[str, str]:
        self.calls.append((audio_wav, out_dir))
        import os

        os.makedirs(out_dir, exist_ok=True)
        vocals = Path(out_dir) / "vocals.wav"
        accompaniment = Path(out_dir) / "no_vocals.wav"
        vocals.write_bytes(b"RIFF-vocals")
        accompaniment.write_bytes(b"RIFF-bgm")
        return str(vocals), str(accompaniment)


class FakeASR:
    def __init__(self):
        self.received: list[str] = []

    def transcribe(self, audio_path, language, on_progress, **kwargs) -> Transcript:
        self.received.append(audio_path)
        on_progress("asr: fake transcribing", 0.5)
        return Transcript(
            source_kind=SourceKind.AUDIO,
            segments=[
                Segment(id="seg_0", text="hello world", start_ms=0, end_ms=1200),
                Segment(id="seg_1", text="second sentence", start_ms=3000, end_ms=4500),
            ],
        )


class FakeVAD:
    def silence_anchors(self, audio_wav: str, min_silence_ms: int = 1500):
        return [(1000, 3500)]


def _fake_extract_audio(input_path: str, output_path: str, sr: int = 16000) -> None:
    Path(output_path).write_bytes(b"RIFF-extracted")


def _fake_run(argv, *args, **kwargs):
    """Emulate ffmpeg: create the output file (last argv element)."""
    out = argv[-1]
    if isinstance(out, str):
        parent = Path(out).parent
        parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(b"RIFF-fake-ffmpeg")


def _make_config(project_id: str, video_path: str) -> PipelineConfig:
    return PipelineConfig(
        project_id=project_id,
        input=InputSpec(type=SourceKind.VIDEO, path=video_path),
        x2t=X2TConfig(
            provider="faster_whisper",
            params={"separate_bgm": True, "vad_silence_protect": True, "diarization": False},
        ),
        pause_after_x2t=False,
        t2t=[T2TNodeConfig(id="translate", provider="mock", params={})],
        t2x=[
            T2XOutputConfig(
                format="dubbed_video",
                provider="cosyvoice2",
                params={"voice_clone": False, "burn_ass": False, "tts_backend": "remote"},
            )
        ],
    )


# --- the contract ------------------------------------------------------------------


@pytest.mark.asyncio
async def test_real_path_video_to_dubbed_video(stores, orch, collector, tmp_path, monkeypatch):
    projects, _glossaries = stores

    # X2T media-layer fakes (patched where the provider looks them up).
    separator = FakeSeparator()
    asr = FakeASR()
    monkeypatch.setattr(fw_mod, "get_separator", lambda backend, **kw: separator)
    monkeypatch.setattr(fw_mod, "get_asr_adapter", lambda backend, **kw: asr)
    monkeypatch.setattr(fw_mod, "get_vad_adapter", lambda backend, **kw: FakeVAD())
    monkeypatch.setattr(fw_mod, "extract_audio", _fake_extract_audio)

    # dubbed_video ffmpeg-layer fakes.
    monkeypatch.setattr(dv_mod, "_run", _fake_run)
    mix_mock = MagicMock(side_effect=lambda a, b, out: Path(out).write_bytes(b"MIX"))
    monkeypatch.setattr(dv_mod, "mix", mix_mock)
    compose_mock = MagicMock(side_effect=lambda v, a, out: Path(out).write_bytes(b"MP4"))
    monkeypatch.setattr(dv_mod, "compose", compose_mock)
    monkeypatch.setattr(dv_mod, "probe_duration_ms", lambda path: 500)

    fake_tts = MagicMock()
    fake_tts.synthesize.side_effect = lambda text, out_wav, **kw: Path(out_wav).write_bytes(b"RIFF")
    monkeypatch.setattr(
        DubbedVideoT2X, "_resolve_tts_adapter", lambda self, backend, model="qwen3-tts": fake_tts
    )
    fake_aligner = MagicMock()
    fake_aligner.fit.return_value = ("aligned.wav", True)
    monkeypatch.setattr(dv_mod, "get_time_stretch_adapter", lambda backend: fake_aligner)

    # A REAL input file — the orchestrator validates existence for non-mock X2T.
    video = tmp_path / "video.mp4"
    video.write_bytes(b"fake video bytes")

    pid = "real_path"
    projects.create(pid, "real path demo")
    await orch.run(_make_config(pid, str(video)), collector)

    # No per-output T2X errors were swallowed; the run completed.
    assert not [e for e in collector.events if e.type == EventType.ERROR]
    assert projects.get_project(pid)["status"] == "completed"

    # --- A1: accompaniment survives in the persistent project X2T workdir ---
    x2t_dir = Path(projects.workdir(pid)) / "x2t"
    bgm = x2t_dir / "no_vocals.wav"
    assert bgm.exists(), "separated accompaniment must survive until T2X"
    assert separator.calls and separator.calls[0][1] == str(x2t_dir)

    # --- A3: silence anchors as metadata only; no split, no text duplication ---
    x2t = projects.load_stage(pid, "x2t", Transcript)
    assert x2t.meta.get("silence_anchors") == [[1000, 3500]]
    assert x2t.meta.get("accompaniment_path") == str(bgm)
    assert [s.text for s in x2t.segments] == ["hello world", "second sentence"]

    # ASR consumed the separated VOCALS, not the raw extracted audio.
    assert asr.received and Path(asr.received[0]).name == "vocals.wav"

    # --- A1+A4: dubbed_video mixed the REAL surviving accompaniment ---
    assert mix_mock.called
    assert mix_mock.call_args.args[1] == str(bgm)
    assert compose_mock.called
    assert fake_tts.synthesize.call_count == 2

    # Artifact registered.
    assert "dubbed_video" in projects.list_artifacts(pid)
