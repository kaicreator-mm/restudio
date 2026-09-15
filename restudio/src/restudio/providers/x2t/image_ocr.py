"""Image OCR X2T provider — uses a multimodal LLM to extract text from images."""

from __future__ import annotations

from typing import ClassVar

from restudio.contracts.segment import SourceKind, Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn
from restudio.media.llm import MultimodalOpenAIAdapter


class ImageOcrX2T:
    provider_id: ClassVar[str] = "image_ocr"

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        return [
            ParamSpec(name="model", type="str", default="qwen-vl", label="Vision model"),
            ParamSpec(name="prompt", type="prompt",
                      default="Transcribe all text in this image verbatim. Preserve line breaks.",
                      label="OCR instruction"),
            ParamSpec(name="temperature", type="float", default=0.2, label="Temperature"),
        ]

    def transcribe(
        self,
        input_path: str,
        source_kind: SourceKind,
        params: dict,
        on_progress: ProgressFn,
        workdir: str | None = None,  # unused: OCR produces no media artifacts
    ) -> Transcript:
        if source_kind != SourceKind.IMAGE:
            raise ValueError("image_ocr only supports image sources")

        on_progress("image_ocr: reading image", 0.2)
        adapter = MultimodalOpenAIAdapter()
        transcript = adapter.transcribe(
            input_path,
            source_kind,
            params.get("prompt")
            or "Transcribe all text in this image verbatim. Preserve line breaks.",
            params.get("model", "qwen-vl"),
            float(params.get("temperature", 0.2)),
        )
        on_progress("image_ocr: done", 1.0)
        return transcript
