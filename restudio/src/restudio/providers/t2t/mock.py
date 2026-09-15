"""Mock T2T — deterministic text transform so the spine runs without LLM keys.

It "translates" by prefixing, and respects `glossary_terms` by appending a note,
just enough for tests to assert glossary plumbing works end-to-end.
"""

from __future__ import annotations

from typing import ClassVar

from restudio.contracts.segment import Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn


class MockT2T:
    provider_id: ClassVar[str] = "mock"

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        return [
            ParamSpec(name="target_lang", type="str", default="zh-CN", label="Target language"),
            ParamSpec(name="duration_constraint", type="bool", default=True, label="Length-constrained"),
            ParamSpec(name="temperature", type="float", default=0.3, label="Temperature"),
        ]

    def process(
        self,
        transcript: Transcript,
        prompt: str | None,
        params: dict,
        glossary_terms: dict[str, str] | None,
        on_progress: ProgressFn,
    ) -> Transcript:
        terms = glossary_terms or {}
        out = transcript.model_copy(deep=True)
        variant = out.meta.get("_variant")
        n = len(out.segments)
        for i, seg in enumerate(out.segments):
            text = seg.text
            for src, tgt in terms.items():
                text = text.replace(src, tgt)  # enforce glossary (mock: literal swap)
            seg.meta["source_text"] = seg.text
            target_lang = params.get("target_lang") or variant or "zh-CN"
            translated = f"[{target_lang}] {text}"
            if variant:
                seg.set_variant_text(variant, translated)
            else:
                seg.text = translated
            on_progress(f"mock t2t: {i + 1}/{n}", (i + 1) / max(n, 1))
        return out
