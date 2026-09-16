"""Pipeline configuration contracts — the compiled execution contract.

The product/domain model lives above this module.  The pipeline remains the
fixed, resumable X2T -> T2T -> T2X execution core; Harnesses compile down into
these types instead of changing the topology.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, model_validator

from restudio.contracts.segment import SourceKind


class InputSpec(BaseModel):
    type: SourceKind
    path: str = Field(..., description="Local path. Local-first execution remains supported.")


class X2TConfig(BaseModel):
    """Stage 1 — a single source-understanding/convergence implementation."""

    enabled: bool = True
    provider: str = Field(..., description="Registered X2T provider id.")
    params: dict[str, Any] = Field(default_factory=dict)


class T2TNodeConfig(BaseModel):
    """One ordered T2T transform/control node.

    ``review`` keeps the legacy unconditional checkpoint.  v0.3 adds
    ``review_if_quality_below`` for Review-by-Exception after quality-scoring
    nodes. The threshold uses the provider's 0..5 ``quality_score.overall``
    convention; when a threshold is configured, missing expected quality scores
    fail closed and require review rather than silently passing.
    """

    id: str = Field(..., description="Stable node id within this pipeline.")
    enabled: bool = True
    provider: str = Field(..., description="Registered T2T provider id; 'control' for fork/merge.")
    prompt: str | None = None
    review: bool = Field(False, description="Pause unconditionally after this node.")
    review_if_quality_below: float | None = Field(
        None,
        ge=0.0,
        le=5.0,
        description=(
            "Pause when a produced segment quality score is below this threshold; "
            "missing expected scores fail closed into review."
        ),
    )
    fork_to: list[str] | None = Field(
        None,
        description="Replicate the current Transcript into named variants before continuing.",
    )
    merge_from: list[str] | None = Field(
        None,
        description="Merge named variants back into the default Transcript.",
    )
    params: dict[str, Any] = Field(default_factory=dict)


class T2XOutputConfig(BaseModel):
    """One independent output in the parallel T2X fan-out."""

    format: str = Field(..., description="Stable output identity, e.g. dubbed_video or subtitle.")
    enabled: bool = True
    provider: str | None = Field(None, description="Registered T2X provider id.")
    prompt: str | None = None
    variant: str | None = Field(None, description="T2T branch to consume; None means default/single.")
    target_lang: str | None = Field(None, description="Target-language hint for the renderer.")
    params: dict[str, Any] = Field(default_factory=dict)


class PipelineConfig(BaseModel):
    """Low-level execution contract produced by a Harness/compiler or Advanced UI."""

    project_id: str
    input: InputSpec
    glossary_id: str | None = Field(None, description="Glossary injected into compatible T2T providers.")
    x2t: X2TConfig
    t2t: list[T2TNodeConfig] = Field(default_factory=list)
    pause_after_x2t: bool = Field(True, description="Pause after source understanding for proofreading.")
    t2x: list[T2XOutputConfig] = Field(default_factory=list)

    @model_validator(mode="after")
    def _stable_execution_identities(self) -> "PipelineConfig":
        node_ids = [node.id for node in self.t2t]
        if len(node_ids) != len(set(node_ids)):
            raise ValueError("T2T node ids must be unique")

        output_ids = [output.format for output in self.t2x]
        if len(output_ids) != len(set(output_ids)):
            raise ValueError("T2X output formats must be unique")
        return self

    def enabled_t2t(self) -> list[T2TNodeConfig]:
        return [node for node in self.t2t if node.enabled]

    def enabled_t2x(self) -> list[T2XOutputConfig]:
        return [output for output in self.t2x if output.enabled]

    def t2t_variants(self) -> list[str]:
        """Return the currently declared variant names after fork/merge control nodes."""
        variants: list[str] = []
        for node in self.enabled_t2t():
            if node.fork_to:
                variants = list(node.fork_to)
            elif node.merge_from:
                variants = []
        return variants
