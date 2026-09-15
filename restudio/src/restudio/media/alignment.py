"""Word-level forced alignment abstraction layer (D3).

Refines segment boundaries into per-word timestamps (`meta["word_timestamps"]`,
the same shape the local faster-whisper adapter already produces:
``[(start_ms, end_ms, word), ...]`` with ABSOLUTE ms).

Two adapters:

- RemoteAlignClient: multipart client for the model-api ``POST /align``
  endpoint (file + transcript + language -> {"words": [...]}).
- LocalAlignStub: there is no light local forced aligner for MVP; the stub
  raises a friendly error pointing at the remote backend.

Alignment is a QUALITY enhancer, not a hard blocker: the X2T provider catches
every failure and continues with the unaligned transcript.
"""

from __future__ import annotations

import os
from typing import ClassVar, Protocol, runtime_checkable

import httpx

from restudio.config import settings
from restudio.contracts.segment import Segment


@runtime_checkable
class Aligner(Protocol):
    """Common interface for any forced-alignment implementation."""

    def align(
        self, audio_path: str, transcript: str, language: str | None = None
    ) -> list[tuple[int, int, str]]:
        """Return ``[(start_ms, end_ms, word), ...]`` for the whole transcript."""
        ...


class RemoteAlignClient:
    """Client for the model-api ``POST /align`` endpoint.

    Expects ``RESTUDIO_ALIGN_API_URL`` and optionally ``RESTUDIO_ALIGN_API_KEY``.
    Multipart contract: ``file`` (audio), ``transcript`` (text), optional
    ``language``. Response: ``{"words": [{"text", "start", "end"}, ...]}`` with
    times in SECONDS (the engine's raw ``start_time``/``end_time`` keys are also
    accepted for robustness).
    """

    name: ClassVar[str] = "remote"

    def __init__(self, base_url: str | None = None, api_key: str | None = None):
        self.base_url = (base_url or settings.align_api_url or "").rstrip("/")
        self.api_key = api_key or settings.align_api_key or ""

    def align(
        self, audio_path: str, transcript: str, language: str | None = None
    ) -> list[tuple[int, int, str]]:
        if not self.base_url:
            raise RuntimeError(
                "Remote align backend selected but RESTUDIO_ALIGN_API_URL is not set."
            )

        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        data: dict[str, str] = {"transcript": transcript}
        if language:
            data["language"] = language

        with open(audio_path, "rb") as f:
            files = {"file": (os.path.basename(audio_path), f, "audio/wav")}
            r = httpx.post(
                f"{self.base_url}/align",
                headers=headers,
                files=files,
                data=data,
                timeout=600,
            )
        r.raise_for_status()
        return [_parse_word(w) for w in r.json().get("words", [])]


class LocalAlignStub:
    """Friendly placeholder: no light local forced aligner ships with MVP."""

    name: ClassVar[str] = "local"

    def align(
        self, audio_path: str, transcript: str, language: str | None = None
    ) -> list[tuple[int, int, str]]:
        raise RuntimeError(
            "No local forced aligner is available. Use align_backend='remote' with "
            "RESTUDIO_ALIGN_API_URL pointing at the restudio-model-api /align endpoint."
        )


def get_align_adapter(backend: str, **kwargs) -> Aligner:
    """Factory used by providers to pick an alignment adapter."""
    backend = backend.lower()
    if backend in ("auto", "remote"):
        return RemoteAlignClient(**kwargs)
    if backend == "local":
        return LocalAlignStub(**kwargs)
    raise ValueError(f"Unknown align backend: {backend}")


def _parse_word(w: dict) -> tuple[int, int, str]:
    """Normalize one aligned word to (start_ms, end_ms, text).

    The model-api WordResponse uses ``start``/``end``; the raw engine emits
    ``start_time``/``end_time``. Accept both, seconds -> ms.
    """
    start = w.get("start", w.get("start_time", 0.0))
    end = w.get("end", w.get("end_time", 0.0))
    return int(float(start) * 1000), int(float(end) * 1000), str(w.get("text", ""))


def _normalize(text: str) -> str:
    """Lowercase alphanumeric projection (keeps CJK; drops space/punctuation)."""
    return "".join(ch.lower() for ch in text if ch.isalnum())


def distribute_words_to_segments(
    segments: list[Segment], words: list[tuple[int, int, str]]
) -> list[Segment] | None:
    """Greedily distribute whole-transcript aligned words onto segments.

    Words come from aligning the JOINED transcript, so their order matches the
    segment order. Each segment consumes words until its (normalized) text is
    covered; the consumed words become ``meta["word_timestamps"]`` — the same
    ``[(start_ms, end_ms, word), ...]`` shape local faster-whisper produces.

    Returns the updated segment list, or ``None`` when the alignment does not
    match the transcript (caller keeps the original segments and warns).
    Never alters segment text or boundaries — only adds word-level detail.
    """
    out: list[Segment] = []
    cursor = 0

    for seg in segments:
        target = _normalize(seg.text)
        if not target:
            out.append(seg)
            continue

        matched: list[tuple[int, int, str]] = []
        buf = ""
        closed = False
        while cursor < len(words):
            start_ms, end_ms, word = words[cursor]
            wnorm = _normalize(word)
            cursor += 1
            if not wnorm:
                continue  # punctuation-only token
            if not target.startswith(buf + wnorm) and not (buf + wnorm).startswith(target):
                return None  # divergence: alignment doesn't match this transcript
            matched.append((start_ms, end_ms, word))
            buf += wnorm
            if len(buf) >= len(target):
                closed = True
                break

        if not closed:
            return None  # ran out of words before covering the segment

        new_seg = seg.model_copy(deep=True)
        new_seg.meta["word_timestamps"] = [list(w) for w in matched]
        out.append(new_seg)

    return out
