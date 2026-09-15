"""TTS abstraction layer for dubbed video output (F3.1/F3.5).

Heavy dependencies (CosyVoice2 / F5-TTS) are optional. Three adapters are provided:

- LocalCosyVoiceTTS: local voice-clone TTS (default per PRD).
- RemoteTTSClient: calls an external TTS API.
- EdgeTTSAdapter: lightweight local fallback using edge-tts (no clone).

Selection happens in the provider via `params["tts_backend"]`.
"""

from __future__ import annotations

import os
from typing import ClassVar, Protocol, runtime_checkable

import httpx

from restudio.config import settings

#: Edge-TTS voices per language prefix, for the no-clone fallback backend.
#: Without this, every target language would be spoken by one zh-CN voice.
_EDGE_VOICES = {
    "zh": "zh-CN-XiaoxiaoNeural",
    "en": "en-US-AriaNeural",
    "es": "es-ES-ElviraNeural",
    "th": "th-TH-PremwadeeNeural",
    "my": "my-MM-NilarNeural",
    "ja": "ja-JP-NanamiNeural",
    "ko": "ko-KR-SunHiNeural",
    "fr": "fr-FR-DeniseNeural",
    "de": "de-DE-KatjaNeural",
    "ru": "ru-RU-SvetlanaNeural",
    "pt": "pt-BR-FranciscaNeural",
    "it": "it-IT-ElsaNeural",
}


def edge_voice_for(language: str | None) -> str:
    """Pick an Edge-TTS voice for a language tag like 'my', 'th-TH', 'zh-CN'."""
    if language:
        key = language.split("-")[0].lower()
        if key in _EDGE_VOICES:
            return _EDGE_VOICES[key]
    return _EDGE_VOICES["zh"]


@runtime_checkable
class TTSAdapter(Protocol):
    """Common interface for any TTS implementation.

    ``ref_text`` is the transcript of ``reference_wav``. Adapters that can use
    it (CosyVoice2 zero-shot, remote model-api) get noticeably better cloning;
    adapters that cannot (Edge-TTS) ignore it.
    """

    def synthesize(
        self,
        text: str,
        out_wav: str,
        reference_wav: str | None = None,
        emotion: str | None = None,
        language: str | None = None,
        ref_text: str | None = None,
    ) -> str: ...


class LocalCosyVoiceTTS:
    """Local CosyVoice2 TTS adapter.

    Expects a local CosyVoice2 installation. Reference audio provides voice clone.
    The model directory comes from the constructor or
    ``RESTUDIO_COSYVOICE_MODEL_DIR`` (B1).
    """

    name: ClassVar[str] = "local"

    def __init__(self, model_dir: str | None = None):
        self.model_dir = model_dir
        self._model = None

    def _load_model(self):
        if self._model is None:
            try:
                # CosyVoice2 is commonly installed from source; try common import paths.
                from cosyvoice.cli.cosyvoice import CosyVoice2
            except ImportError as e:  # pragma: no cover
                raise RuntimeError(
                    "Install CosyVoice2 to use the local TTS backend, or switch to "
                    "tts_backend=edge/remote."
                ) from e
            model_dir = self.model_dir or settings.cosyvoice_model_dir
            if not model_dir:
                raise RuntimeError(
                    "CosyVoice2 model directory is not configured. Set "
                    "RESTUDIO_COSYVOICE_MODEL_DIR (or pass model_dir) to use the "
                    "local TTS backend, or switch to tts_backend=edge/remote."
                )
            self._model = CosyVoice2(model_dir)
        return self._model

    def synthesize(
        self,
        text: str,
        out_wav: str,
        reference_wav: str | None = None,
        emotion: str | None = None,
        language: str | None = None,
        ref_text: str | None = None,
    ) -> str:
        model = self._load_model()
        if reference_wav:
            if emotion and hasattr(model, "inference_instruct2"):
                # Natural-language control ("say it happily") — needs instruct2.
                it = model.inference_instruct2(text, emotion, reference_wav)
            elif not ref_text and hasattr(model, "inference_cross_lingual"):
                # No transcript of the reference: cross-lingual clone is the
                # correct mode (zero_shot with an empty prompt degrades quality).
                it = model.inference_cross_lingual(text, reference_wav)
            else:
                it = model.inference_zero_shot(text, ref_text or "", reference_wav)
        else:
            it = model.inference_sft(text)

        audios = [chunk["tts_speech"] for chunk in it]
        self._save(audios, out_wav)
        return out_wav

    @staticmethod
    def _save(audios, out_wav: str) -> None:
        try:
            import torch
            import torchaudio
        except ImportError as e:
            raise RuntimeError("torch/torchaudio required for local CosyVoice TTS.") from e

        if not audios:
            raise RuntimeError("TTS produced no audio.")
        combined = torch.cat(audios, dim=1)
        # CosyVoice2 outputs 24kHz audio (B1: was 22050, which resampled wrongly).
        torchaudio.save(out_wav, combined, sample_rate=24000)


class EdgeTTSAdapter:
    """Lightweight local TTS fallback using Microsoft Edge TTS.

    No voice cloning. The voice is chosen by ``language`` at synthesize time so
    multilingual fallback doesn't speak every language with a zh-CN voice; an
    explicit constructor voice still wins.
    """

    name: ClassVar[str] = "edge"

    def __init__(self, voice: str | None = None):
        self.voice = voice

    def synthesize(
        self,
        text: str,
        out_wav: str,
        reference_wav: str | None = None,
        emotion: str | None = None,
        language: str | None = None,
        ref_text: str | None = None,  # accepted for interface parity; no cloning
    ) -> str:
        """Sync wrapper around the async Edge-TTS implementation."""
        import asyncio

        return asyncio.run(
            self._synthesize_async(text, out_wav, reference_wav, emotion, language)
        )

    async def _synthesize_async(
        self,
        text: str,
        out_wav: str,
        reference_wav: str | None = None,
        emotion: str | None = None,
        language: str | None = None,
    ) -> str:
        try:
            import edge_tts
        except ImportError as e:  # pragma: no cover
            raise RuntimeError(
                "Install edge-tts to use the edge TTS backend: pip install edge-tts"
            ) from e

        communicate = edge_tts.Communicate(text, self.voice or edge_voice_for(language))
        mp3_path = out_wav.replace(".wav", ".mp3")
        await communicate.save(mp3_path)
        # Convert to wav for downstream ffmpeg mixing.
        from restudio.media.ffmpeg_ops import _run

        _run(["-i", mp3_path, "-ar", "44100", "-ac", "1", out_wav])
        os.remove(mp3_path)
        return out_wav

    # Keep a sync wrapper so the provider (sync) can call it easily.
    def synthesize_sync(
        self,
        text: str,
        out_wav: str,
        reference_wav: str | None = None,
        emotion: str | None = None,
        language: str | None = None,
        ref_text: str | None = None,
    ) -> str:
        import asyncio

        return asyncio.run(
            self.synthesize(text, out_wav, reference_wav, emotion, language, ref_text)
        )


class RemoteTTSClient:
    """Remote TTS adapter.

    Expects `RESTUDIO_TTS_API_URL` and optionally `RESTUDIO_TTS_API_KEY`.
    The endpoint should accept multipart with `text`, optional `reference_audio`,
    optional `ref_text` (transcript of the reference audio), `emotion`,
    `language`, `model`, and return JSON with `audio_url`.

    ``model`` selects the engine on restudio-model-api: "qwen3-tts" (default,
    10 languages) or "voxcpm2" (30 languages, for e.g. Burmese/Thai targets).
    """

    name: ClassVar[str] = "remote"

    def __init__(self, base_url: str | None = None, api_key: str | None = None, model: str = "qwen3-tts"):
        self.base_url = (base_url or settings.tts_api_url or "").rstrip("/")
        self.api_key = api_key or settings.tts_api_key or ""
        self.model = model

    def synthesize(
        self,
        text: str,
        out_wav: str,
        reference_wav: str | None = None,
        emotion: str | None = None,
        language: str | None = None,
        ref_text: str | None = None,
    ) -> str:
        if not self.base_url:
            raise RuntimeError(
                "Remote TTS backend selected but RESTUDIO_TTS_API_URL is not set."
            )

        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        data = {"text": text, "model": self.model}
        if emotion:
            data["emotion"] = emotion
        if language:
            data["language"] = language
        if ref_text:
            data["ref_text"] = ref_text

        files = {}
        if reference_wav:
            files["reference_audio"] = (
                os.path.basename(reference_wav),
                open(reference_wav, "rb"),
                "audio/wav",
            )

        try:
            r = httpx.post(
                f"{self.base_url}/tts",
                headers=headers,
                data=data,
                files=files,
                timeout=600,
            )
        finally:
            for f in files.values():
                f[1].close()
        r.raise_for_status()
        payload = r.json()

        url = payload.get("audio_url")
        if not url:
            raise RuntimeError("Remote TTS response missing audio_url.")

        with httpx.stream("GET", url, timeout=300) as resp:
            resp.raise_for_status()
            with open(out_wav, "wb") as f:
                for chunk in resp.iter_bytes():
                    f.write(chunk)
        return out_wav


def get_tts_adapter(backend: str, **kwargs) -> TTSAdapter:
    """Factory used by providers to pick a TTS adapter."""
    backend = backend.lower()
    if backend in ("auto", "local"):
        return LocalCosyVoiceTTS(**kwargs)
    if backend == "edge":
        return EdgeTTSAdapter(**kwargs)
    if backend == "remote":
        return RemoteTTSClient(**kwargs)
    raise ValueError(f"Unknown TTS backend: {backend}")
