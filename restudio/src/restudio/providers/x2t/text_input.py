"""Plain-text X2T provider — reads a text file and splits it into untimed segments."""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from restudio.contracts.segment import Segment, SourceKind, Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn


class TextInputX2T:
    provider_id: ClassVar[str] = "text_input"

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        return [
            ParamSpec(name="segment_by", type="enum", default="paragraph",
                      choices=["line", "paragraph"], label="Segment by"),
            ParamSpec(name="language", type="str", default="", label="Source language hint"),
        ]

    def transcribe(
        self,
        input_path: str,
        source_kind: SourceKind,
        params: dict,
        on_progress: ProgressFn,
        workdir: str | None = None,  # unused: text sources produce no media artifacts
    ) -> Transcript:
        if source_kind != SourceKind.TEXT:
            raise ValueError("text_input only supports text sources")

        text = Path(input_path).read_text(encoding="utf-8")
        segment_by = params.get("segment_by", "paragraph")

        if segment_by == "line":
            items = [line.strip() for line in text.splitlines() if line.strip()]
        else:
            items = [block.strip() for block in text.split("\n\n") if block.strip()]

        segments = [
            Segment(id=f"seg_{i:04d}", text=item)
            for i, item in enumerate(items)
        ]

        on_progress("text_input: done", 1.0)
        return Transcript(source_kind=SourceKind.TEXT, segments=segments)
