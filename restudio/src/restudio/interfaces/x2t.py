"""X2T stage interface — Media/Source -> Text (multimodal convergence, many-in / one-out).

A provider here may be:
  - a deterministic ASR (faster_whisper, ...), or
  - a multimodal LLM that reads audio/video/image and emits text.

Either way the OUTPUT contract is the same: a Transcript (list of Segments).
Timestamps are produced WHEN the source is time-based; otherwise omitted.
"""

from __future__ import annotations

from typing import ClassVar, Protocol, runtime_checkable

from restudio.contracts.segment import SourceKind, Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn


@runtime_checkable
class X2TProvider(Protocol):
    provider_id: ClassVar[str]

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        """Declare configurable params (see config-follows-implementation)."""
        ...

    def transcribe(
        self,
        input_path: str,
        source_kind: SourceKind,
        params: dict,
        on_progress: ProgressFn,
        workdir: str | None = None,
    ) -> Transcript:
        """Convert a single source into a Transcript.

        MUST set Transcript.source_kind. MUST attach timestamps to segments only
        when source_kind.is_time_based; leave them None otherwise.

        `workdir`, when given, is a PERSISTENT directory owned by the project
        (the orchestrator passes `<project workdir>/x2t`). Intermediate files the
        provider wants to keep for downstream stages — notably the separated
        accompaniment for BGM re-mixing (F1.3) — MUST be written there and MUST
        NOT be deleted. When None, the provider manages its own scratch space.
        """
        ...
