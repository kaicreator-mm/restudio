"""Tests for the voice asset library (D2).

Covers: VoiceAssetStore CRUD, REST endpoints (incl. ref_audio_path validation),
orchestrator resolution of params["voice_id"] into _voice_ref_audio/_voice_ref_text,
and dubbed_video preferring a saved voice over ad-hoc source clipping.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from restudio.contracts.segment import SourceKind, Transcript
from restudio.contracts.voice_asset import VoiceAsset
from restudio.main import app
from restudio.projects.db import connect
from restudio.voices.store import VoiceAssetStore


@pytest.fixture()
def voice_store(tmp_path):
    conn = connect(tmp_path / "voices.db")
    return VoiceAssetStore(conn=conn)


# ---------------------------------------------------------------- store CRUD


def test_store_crud_roundtrip(voice_store):
    voice = VoiceAsset(
        id="amy",
        name="Amy",
        description="warm narrator voice",
        language="en",
        ref_audio_path="/tmp/amy_ref.wav",
        ref_text="Hello, this is Amy.",
    )
    voice_store.create(voice)

    got = voice_store.get("amy")
    assert got is not None
    assert got.name == "Amy"
    assert got.ref_audio_path == "/tmp/amy_ref.wav"
    assert got.ref_text == "Hello, this is Amy."

    listing = voice_store.list_all()
    assert len(listing) == 1 and listing[0]["id"] == "amy"

    voice.name = "Amy v2"
    voice_store.update(voice)
    assert voice_store.get("amy").name == "Amy v2"

    voice_store.delete("amy")
    assert voice_store.get("amy") is None
    assert voice_store.list_all() == []


def test_store_get_missing_returns_none(voice_store):
    assert voice_store.get("nope") is None


# ---------------------------------------------------------------- REST API


@pytest.fixture()
def client(voice_store, monkeypatch):
    monkeypatch.setattr("restudio.api.voices.voices", voice_store)
    return TestClient(app)


def _voice_body(tmp_path: Path, vid: str = "amy") -> dict:
    ref = tmp_path / "amy_ref.wav"
    ref.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")
    return {
        "id": vid,
        "name": "Amy",
        "description": "",
        "language": "en",
        "ref_audio_path": str(ref),
        "ref_text": "Hello, this is Amy.",
    }


def test_api_create_requires_id(client, tmp_path):
    body = _voice_body(tmp_path)
    body.pop("id")
    resp = client.post("/api/voices", json=body)
    assert resp.status_code == 400


def test_api_create_rejects_missing_audio_path(client, tmp_path):
    body = _voice_body(tmp_path)
    body["ref_audio_path"] = str(tmp_path / "does_not_exist.wav")
    resp = client.post("/api/voices", json=body)
    assert resp.status_code == 400
    assert "does not exist" in resp.json()["detail"]


def test_api_create_duplicate_conflict(client, tmp_path):
    assert client.post("/api/voices", json=_voice_body(tmp_path)).status_code == 200
    resp = client.post("/api/voices", json=_voice_body(tmp_path))
    assert resp.status_code == 409


def test_api_full_flow(client, tmp_path):
    body = _voice_body(tmp_path)
    assert client.post("/api/voices", json=body).status_code == 200

    listing = client.get("/api/voices").json()["voices"]
    assert [v["id"] for v in listing] == ["amy"]

    got = client.get("/api/voices/amy").json()["voice"]
    assert got["ref_text"] == "Hello, this is Amy."

    body["name"] = "Amy v2"
    assert client.put("/api/voices/amy", json=body).status_code == 200
    assert client.get("/api/voices/amy").json()["voice"]["name"] == "Amy v2"

    assert client.delete("/api/voices/amy").status_code == 200
    assert client.get("/api/voices/amy").status_code == 404
    assert client.put("/api/voices/amy", json=body).status_code == 404


# -------------------------------------------------- orchestrator resolution


class _CapturingT2X:
    """Fake T2X provider that records the params it receives."""

    def __init__(self):
        self.received: list[dict] = []

    def generate(self, transcript, source_media, prompt, params, workdir, on_progress):
        self.received.append(dict(params))
        out = Path(workdir) / "out.txt"
        out.write_text("ok")
        return str(out)


@pytest.mark.asyncio
async def test_orchestrator_resolves_voice_id_into_params(tmp_path, monkeypatch):
    from restudio.glossary.store import GlossaryStore
    from restudio.pipeline.orchestrator import Orchestrator
    from restudio.projects.store import ProjectStore

    conn = connect(tmp_path / "v.db")
    voices = VoiceAssetStore(conn=conn)
    ref = tmp_path / "voice.wav"
    ref.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")
    voices.create(VoiceAsset(
        id="amy", name="Amy", ref_audio_path=str(ref), ref_text="Amy speaking.",
    ))

    fake = _CapturingT2X()
    monkeypatch.setattr(
        "restudio.pipeline.orchestrator.registry.get_t2x", lambda _id: fake
    )

    orch = Orchestrator(ProjectStore(root=tmp_path / "projects"), GlossaryStore(conn=conn), voices)

    from restudio.contracts.pipeline import PipelineConfig, InputSpec, T2XOutputConfig

    config = PipelineConfig(
        project_id="p1",
        input=InputSpec(type=SourceKind.VIDEO, path="/fake/v.mp4"),
        x2t={"provider": "mock"},
        t2t=[],
        t2x=[T2XOutputConfig(format="dubbed_video", params={"voice_id": "amy"})],
    )
    transcript = Transcript(source_kind=SourceKind.VIDEO, segments=[])

    events = []

    async def emit(ev):
        events.append(ev)

    await orch._run_t2x(config, {"default": transcript}, emit)

    assert len(fake.received) == 1
    assert fake.received[0]["_voice_ref_audio"] == str(ref)
    assert fake.received[0]["_voice_ref_text"] == "Amy speaking."


@pytest.mark.asyncio
async def test_orchestrator_warns_on_unknown_voice_id(tmp_path, monkeypatch):
    from restudio.glossary.store import GlossaryStore
    from restudio.pipeline.orchestrator import Orchestrator
    from restudio.projects.store import ProjectStore

    conn = connect(tmp_path / "v.db")
    voices = VoiceAssetStore(conn=conn)
    fake = _CapturingT2X()
    monkeypatch.setattr(
        "restudio.pipeline.orchestrator.registry.get_t2x", lambda _id: fake
    )
    orch = Orchestrator(ProjectStore(root=tmp_path / "projects"), GlossaryStore(conn=conn), voices)

    from restudio.contracts.pipeline import PipelineConfig, InputSpec, T2XOutputConfig

    config = PipelineConfig(
        project_id="p1",
        input=InputSpec(type=SourceKind.VIDEO, path="/fake/v.mp4"),
        x2t={"provider": "mock"},
        t2t=[],
        t2x=[T2XOutputConfig(format="dubbed_video", params={"voice_id": "ghost"})],
    )
    transcript = Transcript(source_kind=SourceKind.VIDEO, segments=[])

    events = []

    async def emit(ev):
        events.append(ev)

    await orch._run_t2x(config, {"default": transcript}, emit)

    assert len(fake.received) == 1
    assert "_voice_ref_audio" not in fake.received[0]
    assert any("WARNING" in (ev.message or "") for ev in events)


# ---------------------------------------------------- dubbed_video consumer


@patch("restudio.providers.t2x.dubbed_video.DubbedVideoT2X._audio_duration_ms")
@patch("restudio.providers.t2x.dubbed_video._run")
@patch("restudio.providers.t2x.dubbed_video.mix")
@patch("restudio.providers.t2x.dubbed_video.compose")
@patch("restudio.providers.t2x.dubbed_video.DubbedVideoT2X._resolve_tts_adapter")
@patch("restudio.providers.t2x.dubbed_video.get_time_stretch_adapter")
def test_dubbed_video_prefers_saved_voice_asset(
    mock_aligner_factory, mock_tts_factory, mock_compose, mock_mix, mock_run, mock_duration, tmp_path: Path
):
    """D2: _voice_ref_audio (resolved by the orchestrator) must beat source-clip
    cloning, and its ref_text must reach tts.synthesize."""
    mock_duration.return_value = 500
    source_media = str(tmp_path / "source.mp4")
    Path(source_media).write_bytes(b"fake")

    fake_tts = MagicMock()

    def synth(text, out_wav, **kwargs):
        Path(out_wav).write_bytes(b"RIFF\x00\x00\x00\x00WAVE")

    fake_tts.synthesize.side_effect = synth
    mock_tts_factory.return_value = fake_tts

    fake_aligner = MagicMock()
    fake_aligner.fit.return_value = ("aligned.wav", True)
    mock_aligner_factory.return_value = fake_aligner

    def run_creates_output(argv, *a, **k):
        out = argv[-1]
        if isinstance(out, str):
            Path(out).parent.mkdir(parents=True, exist_ok=True)
            Path(out).write_bytes(b"RIFF\x00\x00\x00\x00WAVE")

    mock_run.side_effect = run_creates_output

    saved_voice = tmp_path / "saved_voice.wav"
    saved_voice.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")

    from restudio.contracts.segment import Segment
    from restudio.providers.t2x.dubbed_video import DubbedVideoT2X

    transcript = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[Segment(id="s0", text="hello", start_ms=0, end_ms=1200)],
    )

    DubbedVideoT2X().generate(
        transcript,
        source_media,
        prompt=None,
        params={
            "voice_clone": True,  # would normally cut a clip from source_media
            "burn_ass": False,
            "tts_backend": "remote",
            "_voice_ref_audio": str(saved_voice),
            "_voice_ref_text": "Saved voice reference.",
        },
        workdir=str(tmp_path / "work"),
        on_progress=lambda *_: None,
    )

    assert fake_tts.synthesize.call_count == 1
    kwargs = fake_tts.synthesize.call_args.kwargs
    assert kwargs["reference_wav"] == str(saved_voice)
    assert kwargs["ref_text"] == "Saved voice reference."
    # No ffmpeg cut of the source media was made for the reference clip
    # (vocal-track placement still uses _run, so check ref_* files instead).
    assert not list((tmp_path / "work").glob("ref_*"))
