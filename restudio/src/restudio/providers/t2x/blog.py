"""Blog / show-notes T2X provider (LLM-class, text output — needs NO timing).

STATUS: FUNCTIONAL. Reorders the full transcript text into a publishable doc.

Demonstrates that a T2X output can be LLM-class (declares a `prompt`) and that
text outputs ignore timestamps entirely — same data hub, different consumer.
"""

from __future__ import annotations

import os
from typing import ClassVar

from restudio.contracts.segment import Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn
from restudio.media.llm import get_llm_adapter


class BlogT2X:
    provider_id: ClassVar[str] = "blog_llm"
    output_format: ClassVar[str] = "blog_markdown"

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        return [
            ParamSpec(name="llm_backend", type="enum", default="auto",
                      choices=["auto", "openai", "mock"], label="LLM backend"),
            ParamSpec(name="model", type="str", default="deepseek-chat", label="LLM model"),
            ParamSpec(name="format", type="enum", default="blog",
                      choices=["blog", "show_notes", "highlights"], label="Output format preset"),
            ParamSpec(name="prompt", type="prompt",
                      default="Rewrite the transcript into a well-structured technical blog post "
                              "with headings and bullet points. Keep it faithful.",
                      label="Writing instruction"),
        ]

    _PRESETS: ClassVar[dict[str, str]] = {
        "blog": "Rewrite the transcript into a well-structured technical blog post "
                "with headings and bullet points. Keep it faithful.",
        "show_notes": "Turn the transcript into concise show notes with key topics and timestamps.",
        "highlights": "Extract the top highlights from the transcript as bullet points with timestamps.",
    }

    def generate(
        self,
        transcript: Transcript,
        source_media: str | None,
        prompt: str | None,
        params: dict,
        workdir: str,
        on_progress: ProgressFn,
    ) -> str:
        on_progress("blog: composing", 0.2)
        full_text = "\n".join(s.text for s in transcript.segments)
        instruction = prompt or params.get("prompt") or self._PRESETS.get(params.get("format", "blog"), "blog")

        adapter = get_llm_adapter(params.get("llm_backend", "auto"))
        md = adapter.chat(
            system=instruction,
            user=full_text,
            model=params.get("model", "deepseek-chat"),
            temperature=0.7,
        )

        fmt = params.get("format", "blog")
        filename = {"show_notes": "show_notes.md", "highlights": "highlights.md"}.get(fmt, "blog.md")
        path = os.path.join(workdir, filename)
        with open(path, "w", encoding="utf-8") as f:
            f.write(md)
        on_progress("blog: done", 1.0)
        return path
