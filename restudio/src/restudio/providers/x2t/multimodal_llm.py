"""Multimodal-LLM X2T provider (LLM-CLASS implementation of the X2T slot).

STATUS: STUB. Lower priority than faster_whisper for MVP, but it EXISTS to prove
a key design point: the X2T slot can hold an LLM, and when it does, it DECLARES A
`prompt` PARAM. This is "config follows implementation, not stage" — the same slot
shows different config (and gains a prompt) purely because of what's plugged in.

Implementation spec
-------------------
- Send the audio/video/image to a multimodal model (OpenAI-compatible or vendor SDK)
  with the user's `prompt` (e.g. "transcribe verbatim, keep code and commands as-is,
  ignore background noise").
- For time-based sources, request/parse timestamps if the model supports them; if it
  cannot produce reliable timing, you MAY fall back to omitting timestamps — but then
  downstream timed outputs (dubbed_video/subtitles) won't be available. Document this
  to the user.
"""

from __future__ import annotations

from typing import ClassVar

from restudio.contracts.segment import SourceKind, Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn
from restudio.media.llm import MultimodalOpenAIAdapter


class MultimodalLLMX2T:
    provider_id: ClassVar[str] = "multimodal_llm"

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        # NOTE the prompt param: this is what makes it LLM-class.
        return [
            ParamSpec(name="model", type="str", default="qwen-omni", label="Multimodal model"),
            ParamSpec(name="prompt", type="prompt",
                      default="Transcribe verbatim. Keep code/commands as-is.", label="Transcription instruction"),
            ParamSpec(name="temperature", type="float", default=0.2, label="Temperature"),
        ]

    def transcribe(
        self,
        input_path: str,
        source_kind: SourceKind,
        params: dict,
        on_progress: ProgressFn,
        workdir: str | None = None,  # audio pre-extraction target for video (B4)
    ) -> Transcript:
        on_progress("multimodal_llm: transcribing", 0.2)
        adapter = MultimodalOpenAIAdapter()
        transcript = adapter.transcribe(
            input_path,
            source_kind,
            params.get("prompt") or "Transcribe verbatim. Keep code/commands as-is.",
            params.get("model", "qwen-omni"),
            float(params.get("temperature", 0.2)),
            workdir=workdir,
        )
        on_progress("multimodal_llm: done", 1.0)
        return transcript
