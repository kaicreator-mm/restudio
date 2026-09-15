"""Speaker diarization abstraction layer (F1.5).

Heavy dependency (`pyannote.audio`) is optional. Two adapters are provided:

- LocalPyannoteDiarizer: runs pyannote.audio locally.
- RemoteDiarizerClient: calls an external diarization API.

Selection happens in the provider via `params["diar_backend"]`.
"""

from __future__ import annotations

import os
from typing import ClassVar, Protocol, runtime_checkable

import httpx

from restudio.config import settings


@runtime_checkable
class Diarizer(Protocol):
    """Common interface for any diarization implementation."""

    def diarize(self, audio_wav: str) -> list[tuple[float, float, str]]: ...


class LocalPyannoteDiarizer:
    """Local pyannote.audio adapter."""

    name: ClassVar[str] = "local"

    def __init__(self, model: str = "pyannote/speaker-diarization-3.1", token: str | None = None):
        self.model = model
        self.token = token
        self._pipeline = None

    def _load_pipeline(self):
        if self._pipeline is None:
            try:
                from pyannote.audio import Pipeline
            except ImportError as e:  # pragma: no cover
                raise RuntimeError(
                    "Install pyannote.audio to use the local diarization backend: "
                    "pip install -e \".[diar]\""
                ) from e
            self._pipeline = Pipeline.from_pretrained(self.model, use_auth_token=self.token)
        return self._pipeline

    def diarize(self, audio_wav: str) -> list[tuple[float, float, str]]:
        pipeline = self._load_pipeline()
        diarization = pipeline(audio_wav)
        return [(turn.start, turn.end, speaker) for turn, _, speaker in diarization.itertracks(yield_label=True)]


class RemoteDiarizerClient:
    """Remote diarization adapter.

    Expects `RESTUDIO_DIAR_API_URL` and optionally `RESTUDIO_DIAR_API_KEY`.
    The endpoint should accept a WAV file upload and return JSON with
    `segments: [{start, end, speaker}]` in seconds.
    """

    name: ClassVar[str] = "remote"

    def __init__(self, base_url: str | None = None, api_key: str | None = None):
        self.base_url = (base_url or settings.diar_api_url or "").rstrip("/")
        self.api_key = api_key or settings.diar_api_key or ""

    def diarize(self, audio_wav: str) -> list[tuple[float, float, str]]:
        if not self.base_url:
            raise RuntimeError(
                "Remote diarization backend selected but RESTUDIO_DIAR_API_URL is not set."
            )

        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        with open(audio_wav, "rb") as f:
            files = {"file": (os.path.basename(audio_wav), f, "audio/wav")}
            r = httpx.post(
                f"{self.base_url}/diarize",
                headers=headers,
                files=files,
                timeout=1200,
            )
        r.raise_for_status()
        payload = r.json()

        return [
            (s["start"], s["end"], s["speaker"])
            for s in payload.get("segments", [])
        ]


def get_diarizer(backend: str, **kwargs) -> Diarizer:
    """Factory used by providers to pick a diarizer."""
    backend = backend.lower()
    if backend in ("auto", "local"):
        return LocalPyannoteDiarizer(**kwargs)
    if backend == "remote":
        return RemoteDiarizerClient(**kwargs)
    raise ValueError(f"Unknown diarization backend: {backend}")
