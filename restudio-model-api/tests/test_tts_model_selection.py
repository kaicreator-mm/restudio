"""Tests for TTS model selection (qwen3-tts vs voxcpm2) and language handling."""

from __future__ import annotations

import sys
import types
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from restudio_model_api.config import settings
from restudio_model_api.dependencies import resolve_tts_model
from restudio_model_api.engines.engines import VoxCPMTTSEngine, _qwen_language
from restudio_model_api.main import app

client = TestClient(app)


def test_resolve_tts_model_aliases():
    assert resolve_tts_model(None) is None
    assert resolve_tts_model("") is None
    assert resolve_tts_model("   ") is None
    assert resolve_tts_model("qwen3-tts") == settings.tts_model
    assert resolve_tts_model("Qwen3") == settings.tts_model
    assert resolve_tts_model("tts-1") == settings.tts_model  # legacy default
    assert resolve_tts_model("voxcpm2") == settings.voxcpm_model


def test_resolve_tts_model_passthrough():
    assert resolve_tts_model("org/custom-checkpoint") == "org/custom-checkpoint"


def test_qwen_language_normalization():
    assert _qwen_language("zh-CN") == "Chinese"
    assert _qwen_language("EN") == "English"
    # Tags Qwen3-TTS doesn't model pass through unchanged (engine decides).
    assert _qwen_language("th") == "th"
    assert _qwen_language(None) is None


def test_tts_route_accepts_model_field():
    """The /tts endpoint must expose the engine-selection `model` field."""
    spec = client.get("/openapi.json").json()
    body = spec["paths"]["/tts"]["post"]["requestBody"]
    ref = body["content"]["multipart/form-data"]["schema"]["$ref"]
    name = ref.rsplit("/", 1)[-1]
    assert "model" in spec["components"]["schemas"][name]["properties"]


def test_admin_routes_mounted():
    spec = client.get("/openapi.json").json()
    assert "/admin/status" in spec["paths"]
    assert "/admin/unload" in spec["paths"]


def _fake_soundfile(monkeypatch) -> MagicMock:
    fake_sf = types.ModuleType("soundfile")
    fake_sf.write = MagicMock()  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "soundfile", fake_sf)
    return fake_sf.write


def test_voxcpm_synthesize_duck_types_entry_point(tmp_path, monkeypatch):
    write = _fake_soundfile(monkeypatch)

    class FakeModel:
        def generate_voice_clone(self, **kwargs):
            assert kwargs["text"] == "hello"
            assert kwargs["language"] == "th"
            assert kwargs["ref_audio"] == "ref.wav"
            return [0.0, 0.1, -0.1], 24000

    engine = VoxCPMTTSEngine(settings.voxcpm_model, "cpu", "float32")
    engine._model = FakeModel()  # skip real checkpoint load
    engine.synthesize("hello", str(tmp_path / "out.wav"), ref_audio="ref.wav", language="th")

    write.assert_called_once()
    args = write.call_args.args
    assert args[2] == 24000  # sample rate from the engine result
    assert list(args[1]) == pytest.approx([0.0, 0.1, -0.1])


def test_voxcpm_synthesize_defaults_to_48k(tmp_path, monkeypatch):
    write = _fake_soundfile(monkeypatch)

    class FakeModel:
        def tts(self, **kwargs):
            import numpy as np

            return np.zeros(8, dtype="float32")

    engine = VoxCPMTTSEngine(settings.voxcpm_model, "cpu", "float32")
    engine._model = FakeModel()
    engine.synthesize("hello", str(tmp_path / "out.wav"))

    assert write.call_args.args[2] == 48000


def test_voxcpm_synthesize_raises_without_known_entry_point(monkeypatch):
    _fake_soundfile(monkeypatch)

    class NoAPI:
        pass

    engine = VoxCPMTTSEngine(settings.voxcpm_model, "cpu", "float32")
    engine._model = NoAPI()
    with pytest.raises(RuntimeError, match="no known TTS entry point"):
        engine.synthesize("hello", "out.wav")
