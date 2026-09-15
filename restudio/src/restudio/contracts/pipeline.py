"""Pipeline configuration contracts — the single JSON contract between UI and backend.

DESIGN LOCKS (see CLAUDE.md):

1. FIXED 3 STAGES, SERIAL: x2t -> t2t -> t2x. No DAG, no free wiring.
2. CHANGE CONFIG, NOT TOPOLOGY: users pick implementation, params, prompt
   per node. They CANNOT add/remove/rewire stages.
3. CONFIG FOLLOWS IMPLEMENTATION (not stage): each node carries a free-form
   `params` dict whose meaningful keys are DECLARED BY THE SELECTED PROVIDER
   (see interfaces.ParamSpec). `prompt` is just one possible param surfaced
   to a first-class field because it is common; whether it MATTERS depends on
   whether the chosen provider is an LLM-class implementation, NOT on which
   stage it sits in.
4. STAGE SHAPES DIFFER (do not force symmetry):
   - x2t : single config object  (multimodal convergence: many sources -> one text)
   - t2t : ORDERED LIST of nodes  (serial chain; order matters)
   - t2x : LIST of outputs        (parallel fan-out; independent siblings)
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from restudio.contracts.segment import SourceKind


class InputSpec(BaseModel):
    type: SourceKind
    path: str = Field(..., description="Local path. MVP is local-first; data never leaves the machine.")


class X2TConfig(BaseModel):
    """Stage 1 — single config. Slot may hold a deterministic ASR or a multimodal LLM."""

    enabled: bool = True
    provider: str = Field(..., description="provider_id, e.g. 'faster_whisper' or 'multimodal_llm' or 'mock'")
    # Free-form; meaningful keys declared by the provider's param_schema().
    # e.g. {"separate_bgm": true, "diarization": false, "vad_silence_protect": true}
    # OR (if provider is an LLM): {"prompt": "...", "temperature": 0.2}
    params: dict[str, Any] = Field(default_factory=dict)


class T2TNodeConfig(BaseModel):
    """One node in the T2T chain.

    Order in the list IS the execution order. Nodes may declare fork/merge
    control flow; fork emits multiple Transcript variants, merge collapses
    named variants back into a single Transcript.
    """

    id: str = Field(..., description="Stable node id, e.g. 'scrub' | 'glossary' | 'translate' | 'fork'")
    enabled: bool = True
    provider: str = Field(..., description="provider_id, e.g. 'llm' or 'mock'; 'control' for fork/merge")
    # `prompt` surfaced first-class because most t2t nodes are LLM-driven.
    # Meaningless if provider is not LLM-class.
    prompt: str | None = None
    review: bool = Field(
        False,
        description="If true, pipeline surfaces this node's output for user confirmation "
        "before continuing (e.g. glossary extraction -> confirm terms).",
    )
    # Fork/merge control flow (optional). When present, the orchestrator treats
    # this node as a control-flow step rather than a text transform.
    fork_to: list[str] | None = Field(
        None,
        description="If set, replicate the current Transcript into N named variants "
        "before continuing the chain.",
    )
    merge_from: list[str] | None = Field(
        None,
        description="If set, merge the named variants back into one Transcript. "
        "Each variant's text is stored under meta['text_<variant>'].",
    )
    # Other knobs (target_lang, duration_constraint, temperature, ...) go here,
    # declared by the provider. Kept in params to honor config-follows-implementation.
    params: dict[str, Any] = Field(default_factory=dict)


class T2XOutputConfig(BaseModel):
    """One output in the PARALLEL t2x fan-out. Outputs are independent siblings."""

    format: str = Field(..., description="e.g. 'dubbed_video' | 'bilingual_srt' | 'blog_markdown'")
    enabled: bool = True
    provider: str | None = Field(None, description="provider_id; some formats have a single obvious provider")
    prompt: str | None = None  # meaningful only for LLM-class outputs (e.g. blog)
    # Which T2T variant to consume. None means the default/single variant.
    variant: str | None = Field(None, description="T2T branch to consume, e.g. 'my' | 'th' | 'es'")
    target_lang: str | None = Field(None, description="Target language hint for TTS/subtitle rendering")
    params: dict[str, Any] = Field(default_factory=dict)


class PipelineConfig(BaseModel):
    """The whole contract. The UI's only job is to assemble this object."""

    project_id: str
    input: InputSpec
    glossary_id: str | None = Field(None, description="Injected into the translate node at run time.")

    x2t: X2TConfig
    t2t: list[T2TNodeConfig] = Field(default_factory=list)   # chain with optional fork/merge
    pause_after_x2t: bool = Field(True, description="Human-in-the-loop: pause to proofread the transcript.")
    t2x: list[T2XOutputConfig] = Field(default_factory=list)  # parallel fan-out

    def enabled_t2t(self) -> list[T2TNodeConfig]:
        return [n for n in self.t2t if n.enabled]

    def enabled_t2x(self) -> list[T2XOutputConfig]:
        return [o for o in self.t2x if o.enabled]

    def t2t_variants(self) -> list[str]:
        """Return the set of variant names produced by the T2T chain.

        Computed heuristically from fork_to declarations. A merge node ends
        the previous variant set and returns to a single default stream.
        """
        variants = []
        for node in self.enabled_t2t():
            if node.fork_to:
                variants = list(node.fork_to)
            elif node.merge_from:
                variants = []
        return variants
