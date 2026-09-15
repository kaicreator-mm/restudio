"""Tests for media adapter abstraction layers.

These tests verify that each heavy-dependency domain exposes a common interface
and that remote adapters parse responses correctly. Local adapters are skipped
when their heavy dependencies are not installed.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from restudio.media.asr import RemoteASRClient, get_asr_adapter
from restudio.media.diarization import RemoteDiarizerClient, get_diarizer
from restudio.media.llm import MockLLMAdapter, get_llm_adapter
from restudio.media.separation import RemoteSeparatorClient, get_separator
from restudio.media.timing import FfmpegAtempoStretch, RemoteTimingClient, get_time_stretch_adapter
from restudio.media.tts import EdgeTTSAdapter, RemoteTTSClient, get_tts_adapter
from restudio.media.vad import RemoteVADClient, get_vad_adapter


@pytest.fixture
def dummy_wav(tmp_path: Path) -> str:
    path = tmp_path / "dummy.wav"
    path.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")
    return str(path)


# --- ASR ------------------------------------------------------------------

def test_get_asr_adapter_unknown_backend():
    with pytest.raises(ValueError):
        get_asr_adapter("unknown")


def test_local_faster_whisper_skipped_without_dep():
    pytest.importorskip("faster_whisper", reason="faster-whisper not installed")
    from restudio.media.asr import LocalFasterWhisperASR

    adapter = LocalFasterWhisperASR()
    assert adapter.name == "local"


def test_remote_asr_requires_url(dummy_wav: str):
    client = RemoteASRClient(base_url="", api_key="")
    with pytest.raises(RuntimeError, match="RESTUDIO_ASR_API_URL"):
        client.transcribe(dummy_wav, language=None, on_progress=lambda *_: None)


@patch("restudio.media.asr.httpx.post")
def test_remote_asr_parses_verbose_json(mock_post, dummy_wav: str):
    mock_post.return_value = MagicMock(
        raise_for_status=MagicMock(),
        json=MagicMock(return_value={
            "segments": [
                {"start": 0.0, "end": 2.5, "text": "hello world"},
                {"start": 3.0, "end": 5.0, "text": "second sentence"},
            ]
        }),
    )
    client = RemoteASRClient(base_url="https://asr.example", api_key="k")
    transcript = client.transcribe(dummy_wav, language="en", on_progress=lambda *_: None)

    assert len(transcript.segments) == 2
    assert transcript.segments[0].text == "hello world"
    assert transcript.segments[0].start_ms == 0
    assert transcript.segments[0].end_ms == 2500


# --- Separation -----------------------------------------------------------

def test_get_separator_unknown_backend():
    with pytest.raises(ValueError):
        get_separator("unknown")


def test_local_demucs_skipped_without_dep():
    pytest.importorskip("demucs", reason="demucs not installed")
    from restudio.media.separation import LocalDemucsSeparator

    adapter = LocalDemucsSeparator()
    assert adapter.name == "local"


@patch("restudio.media.separation.httpx.post")
@patch("restudio.media.separation._download")
def test_remote_separator_parses_response(mock_download, mock_post, dummy_wav: str, tmp_path: Path):
    mock_post.return_value = MagicMock(
        raise_for_status=MagicMock(),
        json=MagicMock(return_value={
            "vocals_url": "https://example/v.wav",
            "accompaniment_url": "https://example/a.wav",
        }),
    )
    client = RemoteSeparatorClient(base_url="https://sep.example", api_key="k")
    vocals, accompaniment = client.separate(dummy_wav, str(tmp_path / "out"))

    assert vocals.endswith("vocals.wav")
    assert accompaniment.endswith("accompaniment.wav")
    assert mock_download.call_count == 2


# --- VAD ------------------------------------------------------------------

def test_get_vad_adapter_unknown_backend():
    with pytest.raises(ValueError):
        get_vad_adapter("unknown")


def test_local_silero_vad_skipped_without_dep():
    pytest.importorskip("torch", reason="torch not installed")
    from restudio.media.vad import LocalSileroVAD

    adapter = LocalSileroVAD()
    assert adapter.name == "local"


@patch("restudio.media.vad.httpx.post")
def test_remote_vad_parses_response(mock_post, dummy_wav: str):
    mock_post.return_value = MagicMock(
        raise_for_status=MagicMock(),
        json=MagicMock(return_value={
            "silences": [
                {"start": 1.0, "end": 3.5},
                {"start": 8.0, "end": 9.2},
            ]
        }),
    )
    client = RemoteVADClient(base_url="https://vad.example", api_key="k")
    anchors = client.silence_anchors(dummy_wav, min_silence_ms=1000)

    assert anchors == [(1000, 3500), (8000, 9200)]


# --- Timing ---------------------------------------------------------------

def test_get_time_stretch_adapter_unknown_backend():
    with pytest.raises(ValueError):
        get_time_stretch_adapter("unknown")


def test_local_rubberband_skipped_without_dep():
    pytest.importorskip("pyrubberband", reason="pyrubberband not installed")
    from restudio.media.timing import LocalRubberbandStretch

    adapter = LocalRubberbandStretch()
    assert adapter.name == "local"


@patch("restudio.media.timing.httpx.post")
@patch("restudio.media.timing.httpx.stream")
def test_remote_timing_parses_response(mock_stream, mock_post, dummy_wav: str, tmp_path: Path):
    mock_post.return_value = MagicMock(
        raise_for_status=MagicMock(),
        json=MagicMock(return_value={"audio_url": "https://example/s.wav", "fit_ok": False}),
    )
    mock_stream.return_value.__enter__ = MagicMock(return_value=MagicMock(
        raise_for_status=MagicMock(),
        iter_bytes=MagicMock(return_value=[b"audio"]),
    ))
    mock_stream.return_value.__exit__ = MagicMock(return_value=False)

    out_wav = str(tmp_path / "out.wav")
    client = RemoteTimingClient(base_url="https://align.example", api_key="k")
    path, fit_ok = client.fit(dummy_wav, 5000, out_wav, max_ratio=0.12)

    assert path == out_wav
    assert fit_ok is False


def test_ffmpeg_atempo_adapter_exists():
    adapter = get_time_stretch_adapter("ffmpeg")
    assert isinstance(adapter, FfmpegAtempoStretch)


# --- TTS ------------------------------------------------------------------

def test_get_tts_adapter_unknown_backend():
    with pytest.raises(ValueError):
        get_tts_adapter("unknown")


def test_local_cosyvoice_skipped_without_dep():
    pytest.importorskip("cosyvoice", reason="cosyvoice not installed")
    from restudio.media.tts import LocalCosyVoiceTTS

    adapter = LocalCosyVoiceTTS()
    assert adapter.name == "local"


def test_edge_tts_adapter_exists():
    adapter = EdgeTTSAdapter()
    assert adapter.name == "edge"


@patch("restudio.media.tts.httpx.post")
@patch("restudio.media.tts.httpx.stream")
def test_remote_tts_parses_response(mock_stream, mock_post, tmp_path: Path):
    mock_post.return_value = MagicMock(
        raise_for_status=MagicMock(),
        json=MagicMock(return_value={"audio_url": "https://example/t.wav"}),
    )
    mock_stream.return_value.__enter__ = MagicMock(return_value=MagicMock(
        raise_for_status=MagicMock(),
        iter_bytes=MagicMock(return_value=[b"audio"]),
    ))
    mock_stream.return_value.__exit__ = MagicMock(return_value=False)

    out_wav = str(tmp_path / "out.wav")
    client = RemoteTTSClient(base_url="https://tts.example", api_key="k")
    path = client.synthesize("hello", out_wav, reference_wav=None, emotion="calm")

    assert path == out_wav


@patch("restudio.media.tts.httpx.post")
@patch("restudio.media.tts.httpx.stream")
def test_remote_tts_sends_ref_text(mock_stream, mock_post, dummy_wav: str, tmp_path: Path):
    """B1: the reference transcript travels as the `ref_text` form field."""
    mock_post.return_value = MagicMock(
        raise_for_status=MagicMock(),
        json=MagicMock(return_value={"audio_url": "https://example/t.wav"}),
    )
    mock_stream.return_value.__enter__ = MagicMock(return_value=MagicMock(
        raise_for_status=MagicMock(),
        iter_bytes=MagicMock(return_value=[b"audio"]),
    ))
    mock_stream.return_value.__exit__ = MagicMock(return_value=False)

    client = RemoteTTSClient(base_url="https://tts.example", api_key="k")
    client.synthesize(
        "hello",
        str(tmp_path / "out.wav"),
        reference_wav=dummy_wav,
        ref_text="reference transcript",
        language="th",
    )
    data = mock_post.call_args.kwargs["data"]
    assert data["ref_text"] == "reference transcript"
    assert data["language"] == "th"
    # Reference audio is uploaded too.
    assert "reference_audio" in mock_post.call_args.kwargs["files"]


# --- Local CosyVoice dispatch (B1) -------------------------------------------


def _make_cosyvoice_adapter(monkeypatch):
    """LocalCosyVoiceTTS with an injected fake model (no cosyvoice install needed)."""
    from restudio.media.tts import LocalCosyVoiceTTS

    adapter = LocalCosyVoiceTTS(model_dir="/fake/model")
    model = MagicMock()
    model.inference_cross_lingual.return_value = []
    model.inference_instruct2.return_value = []
    model.inference_zero_shot.return_value = []
    model.inference_sft.return_value = []
    adapter._model = model
    monkeypatch.setattr(LocalCosyVoiceTTS, "_save", staticmethod(lambda audios, out: None))
    return adapter, model


def test_cosyvoice_no_reference_uses_sft(monkeypatch):
    adapter, model = _make_cosyvoice_adapter(monkeypatch)
    adapter.synthesize("hi", "/o.wav")
    assert model.inference_sft.called
    assert not model.inference_zero_shot.called


def test_cosyvoice_reference_without_ref_text_uses_cross_lingual(monkeypatch):
    adapter, model = _make_cosyvoice_adapter(monkeypatch)
    adapter.synthesize("hi", "/o.wav", reference_wav="/ref.wav")
    assert model.inference_cross_lingual.call_args.args == ("hi", "/ref.wav")
    assert not model.inference_zero_shot.called


def test_cosyvoice_reference_with_ref_text_uses_zero_shot(monkeypatch):
    adapter, model = _make_cosyvoice_adapter(monkeypatch)
    adapter.synthesize("hi", "/o.wav", reference_wav="/ref.wav", ref_text="ref transcript")
    assert model.inference_zero_shot.call_args.args == ("hi", "ref transcript", "/ref.wav")


def test_cosyvoice_emotion_uses_instruct2(monkeypatch):
    adapter, model = _make_cosyvoice_adapter(monkeypatch)
    adapter.synthesize("hi", "/o.wav", reference_wav="/ref.wav", emotion="say it happily")
    assert model.inference_instruct2.call_args.args == ("hi", "say it happily", "/ref.wav")


def test_cosyvoice_falls_back_to_zero_shot_without_cross_lingual(monkeypatch):
    """Older CosyVoice builds without inference_cross_lingual still work."""
    from restudio.media.tts import LocalCosyVoiceTTS

    class BareModel:
        def __init__(self):
            self.zero_shot_calls = []

        def inference_zero_shot(self, text, prompt_text, ref_wav):
            self.zero_shot_calls.append((text, prompt_text, ref_wav))
            return []

        def inference_sft(self, *args):
            return []

    adapter = LocalCosyVoiceTTS(model_dir="/fake/model")
    adapter._model = BareModel()
    monkeypatch.setattr(LocalCosyVoiceTTS, "_save", staticmethod(lambda audios, out: None))
    adapter.synthesize("hi", "/o.wav", reference_wav="/ref.wav")
    assert adapter._model.zero_shot_calls == [("hi", "", "/ref.wav")]


def test_cosyvoice_requires_model_dir(monkeypatch):
    """B1: no model dir anywhere -> a friendly, actionable error."""
    import sys
    import types

    from restudio.config import settings
    from restudio.media.tts import LocalCosyVoiceTTS

    # Fake the cosyvoice package so only the config check fires.
    cosy_root = types.ModuleType("cosyvoice")
    cosy_cli = types.ModuleType("cosyvoice.cli")
    cosy_mod = types.ModuleType("cosyvoice.cli.cosyvoice")
    cosy_mod.CosyVoice2 = MagicMock()
    cosy_cli.cosyvoice = cosy_mod
    cosy_root.cli = cosy_cli
    monkeypatch.setitem(sys.modules, "cosyvoice", cosy_root)
    monkeypatch.setitem(sys.modules, "cosyvoice.cli", cosy_cli)
    monkeypatch.setitem(sys.modules, "cosyvoice.cli.cosyvoice", cosy_mod)
    monkeypatch.setattr(settings, "cosyvoice_model_dir", "")

    adapter = LocalCosyVoiceTTS()
    with pytest.raises(RuntimeError, match="RESTUDIO_COSYVOICE_MODEL_DIR"):
        adapter._load_model()


# --- Diarization ----------------------------------------------------------

def test_get_diarizer_unknown_backend():
    with pytest.raises(ValueError):
        get_diarizer("unknown")


def test_local_pyannote_skipped_without_dep():
    pytest.importorskip("pyannote", reason="pyannote.audio not installed")
    from restudio.media.diarization import LocalPyannoteDiarizer

    adapter = LocalPyannoteDiarizer()
    assert adapter.name == "local"


@patch("restudio.media.diarization.httpx.post")
def test_remote_diarizer_parses_response(mock_post, dummy_wav: str):
    mock_post.return_value = MagicMock(
        raise_for_status=MagicMock(),
        json=MagicMock(return_value={
            "segments": [
                {"start": 0.0, "end": 5.0, "speaker": "SPEAKER_00"},
                {"start": 5.5, "end": 10.0, "speaker": "SPEAKER_01"},
            ]
        }),
    )
    client = RemoteDiarizerClient(base_url="https://diar.example", api_key="k")
    turns = client.diarize(dummy_wav)

    assert turns == [(0.0, 5.0, "SPEAKER_00"), (5.5, 10.0, "SPEAKER_01")]


# --- LLM ------------------------------------------------------------------

def test_get_llm_adapter_unknown_backend():
    with pytest.raises(ValueError):
        get_llm_adapter("unknown")


def test_mock_llm_adapter_returns_response():
    adapter = MockLLMAdapter(responses=['[{"id": "s0", "text": "hello"}]'])
    result = adapter.chat("system", "user", "model", 0.3)
    assert result == '[{"id": "s0", "text": "hello"}]'


def test_mock_llm_adapter_echoes_payload_when_no_response():
    adapter = MockLLMAdapter()
    result = adapter.chat(None, 'process this [{"id": "s1", "text": "world"}]', "model", 0.3)
    assert '"id": "s1"' in result
    assert '"text": "world"' in result


def test_openai_adapter_skipped_without_dep():
    pytest.importorskip("openai", reason="openai not installed")
    from restudio.media.llm import OpenAIAdapter

    adapter = OpenAIAdapter()
    assert adapter.name == "openai"


# --- Multimodal adapter: video extracts audio first (B4) ---------------------


def _fake_multimodal_client(monkeypatch, adapter, raw: str):
    from unittest.mock import MagicMock as _M

    client = _M()
    resp = _M()
    resp.choices[0].message.content = raw
    client.chat.completions.create.return_value = resp
    monkeypatch.setattr(adapter, "_client", lambda: client)
    return client


def test_multimodal_video_sends_extracted_audio(tmp_path, monkeypatch):
    from restudio.contracts.segment import SourceKind
    from restudio.media.llm import MultimodalOpenAIAdapter

    extracted = {}

    def fake_extract(input_path, output_path, sr=16000):
        extracted["src"] = input_path
        extracted["out"] = output_path
        Path(output_path).write_bytes(b"RIFF\x00\x00\x00\x00WAVE")

    monkeypatch.setattr("restudio.media.ffmpeg_ops.extract_audio", fake_extract)

    video = tmp_path / "v.mp4"
    video.write_bytes(b"fake video")
    workdir = tmp_path / "wd"

    adapter = MultimodalOpenAIAdapter()
    client = _fake_multimodal_client(monkeypatch, adapter, '[{"text": "hello"}]')

    t = adapter.transcribe(
        str(video), SourceKind.VIDEO, "transcribe", "qwen-omni", workdir=str(workdir)
    )

    # Audio extracted INTO the caller's persistent workdir, video not uploaded.
    assert extracted["src"] == str(video)
    assert extracted["out"] == str(workdir / "multimodal_audio.wav")
    blocks = client.chat.completions.create.call_args.kwargs["messages"][0]["content"]
    audio_blocks = [b for b in blocks if b.get("type") == "input_audio"]
    assert len(audio_blocks) == 1
    assert audio_blocks[0]["input_audio"]["format"] == "wav"
    # Transcript keeps the original (VIDEO) source kind.
    assert t.source_kind == SourceKind.VIDEO
    assert t.segments[0].text == "hello"


def test_multimodal_video_without_workdir_cleans_scratch(tmp_path, monkeypatch):
    from restudio.contracts.segment import SourceKind
    from restudio.media.llm import MultimodalOpenAIAdapter

    created = {}

    def fake_extract(input_path, output_path, sr=16000):
        created["dir"] = Path(output_path).parent
        Path(output_path).write_bytes(b"RIFF")

    monkeypatch.setattr("restudio.media.ffmpeg_ops.extract_audio", fake_extract)

    video = tmp_path / "v.mp4"
    video.write_bytes(b"fake video")

    adapter = MultimodalOpenAIAdapter()
    _fake_multimodal_client(monkeypatch, adapter, "plain text transcript")

    t = adapter.transcribe(str(video), SourceKind.VIDEO, "", "qwen-omni")

    assert not created["dir"].exists(), "scratch dir must be cleaned up"
    assert t.segments[0].text == "plain text transcript"


def test_multimodal_audio_input_not_reextracted(tmp_path, monkeypatch):
    from restudio.contracts.segment import SourceKind
    from restudio.media.llm import MultimodalOpenAIAdapter

    def fail_extract(input_path, output_path, sr=16000):
        raise AssertionError("extract_audio must not run for AUDIO input")

    monkeypatch.setattr("restudio.media.ffmpeg_ops.extract_audio", fail_extract)

    wav = tmp_path / "a.wav"
    wav.write_bytes(b"RIFF")

    adapter = MultimodalOpenAIAdapter()
    client = _fake_multimodal_client(monkeypatch, adapter, "ok")
    adapter.transcribe(str(wav), SourceKind.AUDIO, "", "qwen-omni", workdir=str(tmp_path))
    blocks = client.chat.completions.create.call_args.kwargs["messages"][0]["content"]
    assert any(b.get("type") == "input_audio" for b in blocks)
