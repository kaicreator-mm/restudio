"""Pitch-preserving time-stretch abstraction layer for timeline alignment (F3.5).

Heavy dependency (`pyrubberband`) is optional. Two adapters are provided:

- LocalRubberbandStretch: uses pyrubberband (Rubberband).
- RemoteTimingClient: calls an external audio time-stretch API.

Selection happens in the provider via `params["align_backend"]`.
"""

from __future__ import annotations

import os
from typing import ClassVar, Protocol, runtime_checkable

import httpx

from restudio.config import settings


@runtime_checkable
class TimeStretchAdapter(Protocol):
    """Common interface for any pitch-preserving time-stretch implementation."""

    def fit(
        self, audio_wav: str, target_ms: int, out_wav: str, max_ratio: float = 0.12
    ) -> tuple[str, bool]: ...


class LocalRubberbandStretch:
    """Local Rubberband adapter via pyrubberband."""

    name: ClassVar[str] = "local"

    def fit(
        self, audio_wav: str, target_ms: int, out_wav: str, max_ratio: float = 0.12
    ) -> tuple[str, bool]:
        try:
            import librosa
            import pyrubberband as pyrb
        except ImportError as e:  # pragma: no cover
            raise RuntimeError(
                "Install pyrubberband and librosa to use the local timing backend: "
                "pip install -e \".[align]\""
            ) from e

        y, sr = librosa.load(audio_wav, sr=None, mono=True)
        current_ms = len(y) / sr * 1000
        ratio = target_ms / current_ms

        # Clamp to max_ratio.
        if ratio > 1 + max_ratio:
            ratio = 1 + max_ratio
            fit_ok = False
        elif ratio < 1 - max_ratio:
            ratio = 1 - max_ratio
            fit_ok = False
        else:
            fit_ok = True

        y_stretch = pyrb.time_stretch(y, sr, rate=ratio)
        # time_stretch preserves sample rate; write output.
        import soundfile as sf

        sf.write(out_wav, y_stretch, sr)
        return out_wav, fit_ok


class FfmpegAtempoStretch:
    """Fallback stretch using ffmpeg atempo (no extra Python deps)."""

    name: ClassVar[str] = "ffmpeg"

    def fit(
        self, audio_wav: str, target_ms: int, out_wav: str, max_ratio: float = 0.12
    ) -> tuple[str, bool]:
        from restudio.media.ffmpeg_ops import _run

        current_ms = self._duration_ms(audio_wav)
        ratio = target_ms / current_ms

        if ratio > 1 + max_ratio:
            ratio = 1 + max_ratio
            fit_ok = False
        elif ratio < 1 - max_ratio:
            ratio = 1 - max_ratio
            fit_ok = False
        else:
            fit_ok = True

        _run(["-i", audio_wav, "-filter:a", f"atempo={ratio:.4f}", out_wav])
        return out_wav, fit_ok

    @staticmethod
    def _duration_ms(audio_wav: str) -> float:
        import subprocess

        from restudio.media.ffmpeg_ops import _ffmpeg

        out = subprocess.run(
            [
                _ffmpeg(),
                "-i", audio_wav,
                "-hide_banner",
                "-show_entries", "format=duration",
                "-v", "quiet",
                "-of", "default=noprint_wrappers=1:nokey=1",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return float(out.stdout.strip()) * 1000


class RemoteTimingClient:
    """Remote timing adapter.

    Expects `RESTUDIO_ALIGN_API_URL` and optionally `RESTUDIO_ALIGN_API_KEY`.
    The endpoint should accept a WAV file upload + `target_ms`/`max_ratio` and
    return JSON with `audio_url`.
    """

    name: ClassVar[str] = "remote"

    def __init__(self, base_url: str | None = None, api_key: str | None = None):
        self.base_url = (base_url or settings.align_api_url or "").rstrip("/")
        self.api_key = api_key or settings.align_api_key or ""

    def fit(
        self, audio_wav: str, target_ms: int, out_wav: str, max_ratio: float = 0.12
    ) -> tuple[str, bool]:
        if not self.base_url:
            raise RuntimeError(
                "Remote timing backend selected but RESTUDIO_ALIGN_API_URL is not set."
            )

        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        with open(audio_wav, "rb") as f:
            files = {"file": (os.path.basename(audio_wav), f, "audio/wav")}
            r = httpx.post(
                f"{self.base_url}/stretch",
                headers=headers,
                files=files,
                data={"target_ms": str(target_ms), "max_ratio": str(max_ratio)},
                timeout=600,
            )
        r.raise_for_status()
        payload = r.json()

        url = payload.get("audio_url")
        if not url:
            raise RuntimeError("Remote timing response missing audio_url.")

        fit_ok = bool(payload.get("fit_ok", True))
        with httpx.stream("GET", url, timeout=300) as resp:
            resp.raise_for_status()
            with open(out_wav, "wb") as f:
                for chunk in resp.iter_bytes():
                    f.write(chunk)
        return out_wav, fit_ok


def get_time_stretch_adapter(backend: str, **kwargs) -> TimeStretchAdapter:
    """Factory used by providers to pick a time-stretch adapter."""
    backend = backend.lower()
    if backend in ("auto", "local"):
        # Prefer Rubberband; fall back to ffmpeg atempo if pyrubberband not installed.
        try:
            import pyrubberband  # noqa: F401
            import librosa  # noqa: F401
            return LocalRubberbandStretch(**kwargs)
        except ImportError:
            return FfmpegAtempoStretch(**kwargs)
    if backend == "ffmpeg":
        return FfmpegAtempoStretch(**kwargs)
    if backend == "remote":
        return RemoteTimingClient(**kwargs)
    raise ValueError(f"Unknown timing backend: {backend}")
