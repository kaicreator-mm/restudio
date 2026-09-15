"""Highlights T2X output — top highlights with timestamps."""

from __future__ import annotations

import os
from typing import ClassVar

from restudio.contracts.segment import Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn
from restudio.media.llm import get_llm_adapter


class HighlightsT2X:
    provider_id: ClassVar[str] = "highlights_llm"
    output_format: ClassVar[str] = "highlights_markdown"

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        return [
            ParamSpec(name="llm_backend", type="enum", default="auto",
                      choices=["auto", "openai", "mock"], label="LLM backend"),
            ParamSpec(name="model", type="str", default="deepseek-chat", label="LLM model"),
            ParamSpec(name="prompt", type="prompt",
                      default="Extract the top highlights from the transcript as bullet points with timestamps.",
                      label="Writing instruction"),
        ]

    def generate(
        self,
        transcript: Transcript,
        source_media: str | None,
        prompt: str | None,
        params: dict,
        workdir: str,
        on_progress: ProgressFn,
    ) -> str:
        on_progress("highlights: composing", 0.2)
        os.makedirs(workdir, exist_ok=True)

        variant = params.get("variant")
        lines = []
        for s in transcript.segments:
            prefix = ""
            if s.start_ms is not None:
                prefix = f"[{_format_ts(s.start_ms)}] "
            lines.append(f"{prefix}{s.variant_text(variant)}")
        full_text = "\n".join(lines)

        default_prompt = (
            "Extract the top highlights from the transcript as bullet points with timestamps."
        )
        instruction = prompt or params.get("prompt") or default_prompt

        adapter = get_llm_adapter(params.get("llm_backend", "auto"))
        md = adapter.chat(
            system=instruction,
            user=full_text,
            model=params.get("model", "deepseek-chat"),
            temperature=0.7,
        )

        path = os.path.join(workdir, "highlights.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(md)

        on_progress("highlights: done", 1.0)
        return path


def _format_ts(ms: int) -> str:
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, _ = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}"
