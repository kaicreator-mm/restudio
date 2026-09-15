"""T2T stage interface — Text -> Text (one node in a SERIAL chain).

The whole point of the architecture: "translation" is just ONE T2T node. Cleaning,
glossary extraction, translation, summarization, rewriting, ELI5 — all are T2T
nodes that differ ONLY by prompt. Adding a capability = adding a prompt, not code.

A node receives the running Transcript and returns a new Transcript. It may also
receive the project glossary (the translate node injects it into its prompt to
enforce consistent terminology — glossary is QUALITY infrastructure).
"""

from __future__ import annotations

from typing import ClassVar, Protocol, runtime_checkable

from restudio.contracts.segment import Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn


@runtime_checkable
class T2TProvider(Protocol):
    provider_id: ClassVar[str]

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        ...

    def process(
        self,
        transcript: Transcript,
        prompt: str | None,
        params: dict,
        glossary_terms: dict[str, str] | None,
        on_progress: ProgressFn,
    ) -> Transcript:
        """Transform text -> text.

        - `prompt`: the node's instruction (None/ignored for non-LLM providers).
        - `glossary_terms`: source->target term map to enforce (inject into prompt).
        - `params`: e.g. {"target_lang": "zh-CN", "duration_constraint": true,
          "temperature": 0.3}. For duration_constraint=true, the provider should
          pass each segment's duration_ms (when present) into the prompt so the
          model controls output length (length-constrained paraphrase).
        - Long input: chunk on sentence boundaries with overlap; inject glossary +
          already-decided translations into each chunk for cross-chunk consistency.
        """
        ...
