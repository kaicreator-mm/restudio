"""ASR abstraction layer.

Heavy dependency (`faster-whisper`/`torch`) is optional. Two adapters are provided:

- LocalFasterWhisperASR: runs faster-whisper locally.
- RemoteASRClient: calls an external ASR API (OpenAI-compatible
  `/audio/transcriptions` with `response_format=verbose_json`, or a custom
  endpoint returning segments).

Selection happens in the provider via `params["backend"]`.
"""

from __future__ import annotations

import os
from typing import ClassVar, Protocol, runtime_checkable

import httpx

from restudio.config import settings
from restudio.contracts.segment import Segment, SourceKind, Transcript
from restudio.interfaces._common import ProgressFn


@runtime_checkable
class ASRAdapter(Protocol):
    """Common interface for any ASR implementation."""

    def transcribe(
        self,
        audio_path: str,
        language: str | None,
        on_progress: ProgressFn,
        **kwargs,
    ) -> Transcript: ...


class LocalFasterWhisperASR:
    """Local faster-whisper adapter."""

    name: ClassVar[str] = "local"

    def __init__(self, model_size: str = "large-v3", device: str = "auto", compute_type: str = "default"):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self._model = None

    def _load_model(self):
        if self._model is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as e:  # pragma: no cover
                raise RuntimeError(
                    "Install faster-whisper to use the local ASR backend: "
                    "pip install -e \".[asr]\""
                ) from e
            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
            )
        return self._model

    def transcribe(
        self,
        audio_path: str,
        language: str | None,
        on_progress: ProgressFn,
        **kwargs,
    ) -> Transcript:
        model = self._load_model()
        on_progress("asr: loading model", 0.05)

        segments, info = model.transcribe(
            audio_path,
            language=language or None,
            word_timestamps=True,
            vad_filter=True,
            condition_on_previous_text=True,
        )
        on_progress(f"asr: transcribing ({info.language}, {info.language_probability:.2f})", 0.1)

        segs: list[Segment] = []
        for seg in segments:
            start_ms = int(seg.start * 1000)
            end_ms = int(seg.end * 1000)
            # Prefer word-level timestamps when available; otherwise use segment.
            words = getattr(seg, "words", None) or []
            word_level = [(int(w.start * 1000), int(w.end * 1000), w.word) for w in words]
            meta: dict = {"word_timestamps": word_level} if word_level else {}
            segs.append(
                Segment(
                    id=f"seg_{len(segs)}",
                    text=seg.text.strip(),
                    start_ms=start_ms,
                    end_ms=end_ms,
                    meta=meta,
                )
            )
            on_progress(f"asr: segment {len(segs)}", min(0.1 + 0.85 * len(segs) / max(len(segs) + 1, 1), 0.95))

        on_progress("asr: done", 1.0)
        return Transcript(source_kind=SourceKind.AUDIO, segments=segs)


class RemoteASRClient:
    """Remote ASR adapter.

    Expects `RESTUDIO_ASR_API_URL` and optionally `RESTUDIO_ASR_API_KEY`.
    Supports OpenAI-compatible `/audio/transcriptions` with
    `response_format=verbose_json`.
    """

    name: ClassVar[str] = "remote"

    def __init__(self, base_url: str | None = None, api_key: str | None = None, model: str = "whisper-1"):
        self.base_url = (base_url or settings.asr_api_url or "").rstrip("/")
        self.api_key = api_key or settings.asr_api_key or ""
        self.model = model

    def transcribe(
        self,
        audio_path: str,
        language: str | None,
        on_progress: ProgressFn,
        **kwargs,
    ) -> Transcript:
        if not self.base_url:
            raise RuntimeError(
                "Remote ASR backend selected but RESTUDIO_ASR_API_URL is not set."
            )

        on_progress("asr: uploading audio", 0.1)

        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        data = {"model": self.model, "response_format": "verbose_json"}
        if language:
            data["language"] = language

        with open(audio_path, "rb") as f:
            files = {"file": (os.path.basename(audio_path), f, "audio/wav")}
            r = httpx.post(
                f"{self.base_url}/audio/transcriptions",
                headers=headers,
                data=data,
                files=files,
                timeout=600,
            )
        r.raise_for_status()
        payload = r.json()

        on_progress("asr: parsing result", 0.9)
        segs: list[Segment] = []
        for i, seg in enumerate(payload.get("segments", [])):
            segs.append(
                Segment(
                    id=f"seg_{i}",
                    text=seg.get("text", "").strip(),
                    start_ms=int(seg.get("start", 0) * 1000),
                    end_ms=int(seg.get("end", 0) * 1000),
                )
            )

        on_progress("asr: done", 1.0)
        return Transcript(source_kind=SourceKind.AUDIO, segments=segs)


def get_asr_adapter(backend: str, **kwargs) -> ASRAdapter:
    """Factory used by providers to pick an ASR adapter."""
    backend = backend.lower()
    if backend in ("auto", "local"):
        return LocalFasterWhisperASR(**kwargs)
    if backend == "remote":
        return RemoteASRClient(**kwargs)
    raise ValueError(f"Unknown ASR backend: {backend}")
