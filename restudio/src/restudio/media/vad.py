"""Voice-activity detection abstraction layer -> teaching-pause protection (F1.4).

Heavy dependency (`torch` + Silero model) is optional. Two adapters are provided:

- LocalSileroVAD: runs Silero VAD locally.
- RemoteVADClient: calls an external VAD API.

Selection happens in the provider via `params["vad_backend"]`.
"""

from __future__ import annotations

import os
from typing import ClassVar, Protocol, runtime_checkable

import httpx

from restudio.config import settings


@runtime_checkable
class VADAdapter(Protocol):
    """Common interface for any VAD implementation."""

    def silence_anchors(self, audio_wav: str, min_silence_ms: int = 1500) -> list[tuple[int, int]]: ...


class LocalSileroVAD:
    """Local Silero VAD adapter."""

    name: ClassVar[str] = "local"

    def __init__(self, threshold: float = 0.5):
        self.threshold = threshold

    def silence_anchors(self, audio_wav: str, min_silence_ms: int = 1500) -> list[tuple[int, int]]:
        try:
            import torch
        except ImportError as e:  # pragma: no cover
            raise RuntimeError(
                "Install torch to use the local VAD backend: pip install torch"
            ) from e

        try:
            model, utils = torch.hub.load(
                repo_or_dir="snakers4/silero-vad",
                model="silero_vad",
                force_reload=False,
                onnx=False,
            )
            get_speech_timestamps, *_ = utils
        except Exception as e:
            raise RuntimeError("Failed to load Silero VAD model.") from e

        wav = self._read_wav(audio_wav)
        speech_timestamps = get_speech_timestamps(
            wav,
            model,
            threshold=self.threshold,
            sampling_rate=16000,
            return_seconds=True,
        )

        # Convert speech timestamps to silence gaps.
        anchors: list[tuple[int, int]] = []
        prev_end = 0.0
        for ts in speech_timestamps:
            start = ts["start"]
            if start - prev_end >= min_silence_ms / 1000.0:
                anchors.append((int(prev_end * 1000), int(start * 1000)))
            prev_end = ts["end"]

        return anchors

    @staticmethod
    def _read_wav(audio_wav: str):
        try:
            import torch
        except ImportError as e:
            raise RuntimeError("Install torch to use local VAD backend.") from e

        try:
            from scipy.io import wavfile
        except ImportError as e:
            raise RuntimeError("Install scipy to use local VAD backend.") from e

        sr, wav = wavfile.read(audio_wav)
        if wav.ndim > 1:
            wav = wav.mean(axis=1)
        if sr != 16000:
            # Simple resample
            import scipy.signal

            num = int(len(wav) * 16000 / sr)
            wav = scipy.signal.resample(wav, num)
        return torch.tensor(wav, dtype=torch.float32)


class RemoteVADClient:
    """Remote VAD adapter.

    Expects `RESTUDIO_VAD_API_URL` and optionally `RESTUDIO_VAD_API_KEY`.
    The endpoint should accept a WAV file upload and return JSON with
    `silences: [{start, end}]` in seconds.
    """

    name: ClassVar[str] = "remote"

    def __init__(self, base_url: str | None = None, api_key: str | None = None):
        self.base_url = (base_url or settings.vad_api_url or "").rstrip("/")
        self.api_key = api_key or settings.vad_api_key or ""

    def silence_anchors(self, audio_wav: str, min_silence_ms: int = 1500) -> list[tuple[int, int]]:
        if not self.base_url:
            raise RuntimeError(
                "Remote VAD backend selected but RESTUDIO_VAD_API_URL is not set."
            )

        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        with open(audio_wav, "rb") as f:
            files = {"file": (os.path.basename(audio_wav), f, "audio/wav")}
            r = httpx.post(
                f"{self.base_url}/vad",
                headers=headers,
                files=files,
                data={"min_silence_ms": str(min_silence_ms)},
                timeout=600,
            )
        r.raise_for_status()
        payload = r.json()

        anchors: list[tuple[int, int]] = []
        for s in payload.get("silences", []):
            anchors.append((int(s["start"] * 1000), int(s["end"] * 1000)))
        return anchors


def get_vad_adapter(backend: str, **kwargs) -> VADAdapter:
    """Factory used by providers to pick a VAD adapter."""
    backend = backend.lower()
    if backend in ("auto", "local"):
        return LocalSileroVAD(**kwargs)
    if backend == "remote":
        return RemoteVADClient(**kwargs)
    raise ValueError(f"Unknown VAD backend: {backend}")
