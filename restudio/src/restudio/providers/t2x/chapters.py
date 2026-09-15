"""Chapters T2X output — writes a YouTube chapters description from segment meta.

This provider expects a T2T node to have written `chapter_title` into
`Segment.meta`. It is intentionally lightweight: the heavy lifting is just a
prompt in the T2T stage, proving "new capability = new prompt, not new code".
"""

from __future__ import annotations

import os
from typing import ClassVar

from restudio.contracts.segment import Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn


class ChaptersT2X:
    provider_id: ClassVar[str] = "chapters"
    output_format: ClassVar[str] = "chapters_txt"

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        return []

    def generate(
        self,
        transcript: Transcript,
        source_media: str | None,
        prompt: str | None,
        params: dict,
        workdir: str,
        on_progress: ProgressFn,
    ) -> str:
        lines = []
        n = len(transcript.segments)
        for i, seg in enumerate(transcript.segments):
            title = seg.meta.get("chapter_title")
            if not title or seg.start_ms is None:
                continue
            ts = _format_youtube_ts(seg.start_ms)
            lines.append(f"{ts} {title}")
            on_progress(f"chapters: {i + 1}/{n}", (i + 1) / max(n, 1))

        path = os.path.join(workdir, "chapters.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return path


def _format_youtube_ts(ms: int) -> str:
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, _ = divmod(ms, 1000)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"
