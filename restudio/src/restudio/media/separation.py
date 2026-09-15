"""Vocal / accompaniment separation abstraction layer (BGM preservation, F1.3).

Heavy dependency (`demucs`/`torch`) is optional. Two adapters are provided:

- LocalDemucsSeparator: runs Demucs htdemucs locally.
- RemoteSeparatorClient: calls an external separation API.

Selection happens in the provider via `params["sep_backend"]`.
"""

from __future__ import annotations

import os
from typing import ClassVar, Protocol, runtime_checkable

import httpx

from restudio.config import settings


@runtime_checkable
class Separator(Protocol):
    """Common interface for any vocal/accompaniment separator."""

    def separate(self, audio_wav: str, out_dir: str) -> tuple[str, str]: ...


class LocalDemucsSeparator:
    """Local Demucs htdemucs adapter."""

    name: ClassVar[str] = "local"

    def __init__(self, model: str = "htdemucs"):
        self.model = model

    def separate(self, audio_wav: str, out_dir: str) -> tuple[str, str]:
        try:
            import demucs.separate
        except ImportError as e:  # pragma: no cover
            raise RuntimeError(
                "Install demucs to use the local separation backend: "
                "pip install -e \".[sep]\""
            ) from e

        # Demucs expects an output directory and writes `<out_dir>/<model>/<stem>.wav`.
        # NOTE: wav output (no --mp3) — the filenames below must match what demucs
        # actually produces with `--two-stems vocals`.
        os.makedirs(out_dir, exist_ok=True)
        demucs.separate.main(
            ["--two-stems", "vocals", "-n", self.model, "-o", out_dir, audio_wav]
        )
        model_dir = os.path.join(out_dir, self.model)
        vocals = os.path.join(model_dir, "vocals.wav")
        accompaniment = os.path.join(model_dir, "no_vocals.wav")
        if not os.path.exists(vocals) or not os.path.exists(accompaniment):
            raise RuntimeError(f"Demucs did not produce expected outputs in {model_dir}")
        return vocals, accompaniment


class RemoteSeparatorClient:
    """Remote separation adapter.

    Expects `RESTUDIO_SEP_API_URL` and optionally `RESTUDIO_SEP_API_KEY`.
    The endpoint should accept a WAV file upload and return JSON with
    `vocals_url` and `accompaniment_url` (or inline base64).
    """

    name: ClassVar[str] = "remote"

    def __init__(self, base_url: str | None = None, api_key: str | None = None):
        self.base_url = (base_url or settings.sep_api_url or "").rstrip("/")
        self.api_key = api_key or settings.sep_api_key or ""

    def separate(self, audio_wav: str, out_dir: str) -> tuple[str, str]:
        if not self.base_url:
            raise RuntimeError(
                "Remote separation backend selected but RESTUDIO_SEP_API_URL is not set."
            )

        os.makedirs(out_dir, exist_ok=True)
        vocals_path = os.path.join(out_dir, "vocals.wav")
        accompaniment_path = os.path.join(out_dir, "accompaniment.wav")

        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        with open(audio_wav, "rb") as f:
            files = {"file": (os.path.basename(audio_wav), f, "audio/wav")}
            r = httpx.post(
                f"{self.base_url}/separate",
                headers=headers,
                files=files,
                timeout=1200,
            )
        r.raise_for_status()
        payload = r.json()

        _download(payload.get("vocals_url"), vocals_path)
        _download(payload.get("accompaniment_url"), accompaniment_path)
        return vocals_path, accompaniment_path


def _download(url: str | None, dest: str) -> None:
    if not url:
        raise RuntimeError("Remote separation response missing audio URL.")

    with httpx.stream("GET", url, timeout=300) as resp:
        resp.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in resp.iter_bytes():
                f.write(chunk)


def get_separator(backend: str, **kwargs) -> Separator:
    """Factory used by providers to pick a separator."""
    backend = backend.lower()
    if backend in ("auto", "local"):
        return LocalDemucsSeparator(**kwargs)
    if backend == "remote":
        return RemoteSeparatorClient(**kwargs)
    raise ValueError(f"Unknown separation backend: {backend}")
