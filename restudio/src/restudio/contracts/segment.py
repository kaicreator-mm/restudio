"""Inter-stage payload contracts.

DESIGN LOCK (do not weaken without updating CLAUDE.md / ARCHITECTURE.md):

    The mandatory payload passed between pipeline stages is TEXT, optionally
    enriched with structured metadata. Timestamps (start_ms / end_ms) and
    speaker_id are OPTIONAL annotations that exist ONLY when the source is
    time-based media (video / audio). Plain-text or image (OCR) sources have
    NO timestamps.

    The `meta` dictionary may carry execution semantics (e.g. `_variant`,
    `_fork_from`) and per-variant text (e.g. `text_my`, `text_es`). Ordinary
    providers should treat unknown meta keys as opaque.

    Downstream consumers (T2X) use timestamps WHEN PRESENT (e.g. to build a
    dubbed video or aligned subtitles) and ignore them when absent (e.g. when
    producing a blog post). Never assume a Segment has timing.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class SourceKind(str, Enum):
    """What kind of source produced these segments.

    Determines whether timestamps are meaningful. video/audio -> timed.
    image (OCR) / text -> untimed.
    """

    VIDEO = "video"
    AUDIO = "audio"
    IMAGE = "image"  # OCR (V1 input; interface reserved in MVP)
    TEXT = "text"    # plain text (V1 input; interface reserved in MVP)

    @property
    def is_time_based(self) -> bool:
        return self in (SourceKind.VIDEO, SourceKind.AUDIO)


class Segment(BaseModel):
    """One unit of text flowing through the pipeline.

    `text` is the only required field. Everything else is optional metadata.
    """

    id: str = Field(..., description="Stable id, e.g. 'seg_0001'")
    text: str = Field(..., description="The text. ALWAYS present. This is the contract.")

    # --- OPTIONAL: present only for time-based sources (video/audio) ---
    start_ms: int | None = Field(None, description="Start time in ms. None for text/image sources.")
    end_ms: int | None = Field(None, description="End time in ms. None for text/image sources.")
    speaker_id: str | None = Field(None, description="e.g. 'spk_A'. Present only if diarization ran.")

    # --- OPTIONAL: carried so downstream stages can act on upstream decisions ---
    # e.g. an emotion label emitted by a T2T node for the TTS stage to consume,
    # or per-variant translations like {"text_my": "...", "text_es": "..."}.
    meta: dict[str, Any] = Field(default_factory=dict)

    @property
    def has_timing(self) -> bool:
        return self.start_ms is not None and self.end_ms is not None

    @property
    def duration_ms(self) -> int | None:
        if self.start_ms is None or self.end_ms is None:
            return None
        return self.end_ms - self.start_ms

    def variant_text(self, variant: str | None) -> str:
        """Return text for a named variant, falling back to the canonical text.

        Used by T2X outputs that consume a specific T2T branch (e.g. dubbed
        video in Burmese). If the variant key is absent, the canonical `text`
        is returned so non-forked pipelines keep working unchanged.
        """
        if not variant:
            return self.text
        key = f"text_{variant}"
        if key in self.meta:
            return self.meta[key]
        return self.text

    def set_variant_text(self, variant: str | None, value: str) -> None:
        """Store text for a named variant.

        Storing under the canonical key when variant is None/empty preserves
        the "text is the contract" invariant for simple pipelines.
        """
        if not variant:
            self.text = value
        else:
            self.meta[f"text_{variant}"] = value


class Transcript(BaseModel):
    """The X2T output and the canonical 'data hub' that T2T reshapes and T2X fans out from.

    A list of Segments plus the source kind so consumers know whether timing exists.
    """

    source_kind: SourceKind
    segments: list[Segment] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)

    @property
    def is_timed(self) -> bool:
        return self.source_kind.is_time_based

    @property
    def variant(self) -> str | None:
        """Execution-branch tag assigned by a fork node."""
        return self.meta.get("_variant")

    @variant.setter
    def variant(self, value: str | None) -> None:
        if value is None:
            self.meta.pop("_variant", None)
        else:
            self.meta["_variant"] = value
