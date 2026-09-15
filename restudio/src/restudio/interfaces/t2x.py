"""T2X stage interface — Text -> Media (PARALLEL fan-out, one-in / many-out).

Each provider produces ONE output format from the SAME shared Transcript. Providers
are independent siblings: they run in parallel, one failing must not block others,
and adding a new output format is a pure addition (no change to the spine or to
other outputs). This is why a new output costs <10%.

A provider returns the PATH of the artifact it produced.
"""

from __future__ import annotations

from typing import ClassVar, Protocol, runtime_checkable

from restudio.contracts.segment import Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn


@runtime_checkable
class T2XProvider(Protocol):
    provider_id: ClassVar[str]
    output_format: ClassVar[str]  # e.g. "dubbed_video" | "bilingual_srt" | "blog_markdown"

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        ...

    def generate(
        self,
        transcript: Transcript,
        source_media: str | None,
        prompt: str | None,
        params: dict,
        workdir: str,
        on_progress: ProgressFn,
    ) -> str:
        """Produce one artifact, return its file path.

        - `source_media`: original media path (needed by dubbed_video to re-mix
          the locked background track; None/ignored for text-only outputs).
        - Outputs that need timing (dubbed_video, subtitles) require
          transcript.is_timed; text outputs (blog) do not.
        - `prompt`: instruction for LLM-class outputs (e.g. blog style). Ignored
          by deterministic outputs.
        """
        ...
