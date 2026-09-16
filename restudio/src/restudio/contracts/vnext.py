"""Restudio vNext product-level contracts.

These contracts sit above ``PipelineConfig``.  They preserve the frozen
X2T -> T2T -> T2X execution topology while giving product-level concepts
(Target Design, Harnesses, Review, Evidence and Memory) explicit durable state.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field

from restudio.contracts.segment import Segment, SourceKind, Transcript


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ContentIR(BaseModel):
    """Versioned canonical semantic envelope.

    v1 remains losslessly compatible with the existing Transcript contract.
    Richer structure/annotations may be added without breaking legacy providers.
    """

    schema_version: Literal["content-ir/1"] = "content-ir/1"
    source_kind: SourceKind
    segments: list[Segment] = Field(default_factory=list)
    structure: dict[str, Any] = Field(default_factory=dict)
    variants: dict[str, Any] = Field(default_factory=dict)
    annotations: list[dict[str, Any]] = Field(default_factory=list)
    constraints: dict[str, Any] = Field(default_factory=dict)
    provenance: list[dict[str, Any]] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_transcript(cls, transcript: Transcript) -> "ContentIR":
        return cls(
            source_kind=transcript.source_kind,
            segments=[segment.model_copy(deep=True) for segment in transcript.segments],
            meta=dict(transcript.meta),
        )

    def to_transcript(self) -> Transcript:
        return Transcript(
            source_kind=self.source_kind,
            segments=[segment.model_copy(deep=True) for segment in self.segments],
            meta=dict(self.meta),
        )


class HumanIntent(BaseModel):
    """Structured state extracted from chat/form interaction."""

    purpose: str | None = None
    audience: str | None = None
    usage_context: str | None = None
    desired_language: str | None = None
    direction: str | None = None
    freeform_notes: str | None = None
    certainty: float = Field(0.5, ge=0.0, le=1.0)
    confirmed_fields: list[str] = Field(default_factory=list)


class TargetXProposal(BaseModel):
    id: str
    target_type: str
    title: str
    rationale: str
    score: float = Field(ge=0.0, le=1.0)
    ranking_basis: Literal["heuristic_priority"] = "heuristic_priority"
    expected_value: str | None = None
    estimated_effort: Literal["low", "medium", "high"] = "medium"
    required_confirmations: list[str] = Field(default_factory=list)
    available: bool = True
    unavailable_reason: str | None = None


class ReviewMode(str, Enum):
    HUMAN_APPROVAL = "human_approval"
    EXCEPTION_ONLY = "exception_only"
    SAMPLED = "sampled"
    AUTOMATIC = "automatic"


class QualityLevel(str, Enum):
    DRAFT = "draft"
    STANDARD = "standard"
    PROFESSIONAL = "professional"


class TargetXSpecification(BaseModel):
    id: str
    project_id: str
    revision: int = 1
    target_type: str
    audience: str | None = None
    purpose: str | None = None
    usage_context: str | None = None
    target_language: str | None = None
    quality: QualityLevel = QualityLevel.PROFESSIONAL
    review_mode: ReviewMode = ReviewMode.EXCEPTION_ONLY
    requirements: dict[str, Any] = Field(default_factory=dict)
    constraints: dict[str, Any] = Field(default_factory=dict)
    accepted: bool = False
    created_at: str = Field(default_factory=_now)


class HarnessMaturity(str, Enum):
    STARTER = "starter"
    STRONG_CANDIDATE = "strong_candidate"
    BLOCKED = "blocked"


class HarnessStep(BaseModel):
    id: str
    stage: Literal["x2t", "t2t", "t2x"]
    provider: str
    enabled: bool = True
    prompt: str | None = None
    review: bool = False
    review_if_quality_below: float | None = Field(None, ge=0.0, le=5.0)
    params: dict[str, Any] = Field(default_factory=dict)
    output_format: str | None = None


class HarnessOutputRequirement(BaseModel):
    """Snapshot-friendly acceptance contract for one T2X output."""

    format: str
    required: bool = True
    description: str = ""
    acceptance: list[str] = Field(default_factory=list)


class TransformationHarness(BaseModel):
    id: str
    version: str
    name: str
    description: str = ""
    source_kinds: list[SourceKind]
    target_type: str
    steps: list[HarnessStep]
    maturity: HarnessMaturity = HarnessMaturity.STARTER
    executable: bool = True
    blocked_reason: str | None = None
    workflow: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    failure_patterns: list[str] = Field(default_factory=list)
    recovery: list[str] = Field(default_factory=list)
    output_requirements: list[HarnessOutputRequirement] = Field(default_factory=list)
    acceptance: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class ProductionPlan(BaseModel):
    id: str
    project_id: str
    target_spec_id: str
    harness_id: str
    harness_version: str
    pipeline_config: dict[str, Any]
    output_requirements: list[HarnessOutputRequirement] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=_now)

    @property
    def required_outputs(self) -> list[str]:
        return [item.format for item in self.output_requirements if item.required]


class TargetDesignSession(BaseModel):
    id: str
    project_id: str
    source_summary: dict[str, Any] = Field(default_factory=dict)
    intent: HumanIntent = Field(default_factory=HumanIntent)
    proposals: list[TargetXProposal] = Field(default_factory=list)
    selected_proposal_ids: list[str] = Field(default_factory=list)
    specs: list[TargetXSpecification] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    conversation: list[dict[str, str]] = Field(default_factory=list)
    revision: int = 1
    updated_at: str = Field(default_factory=_now)


class ReviewStatus(str, Enum):
    OPEN = "open"
    RESOLVED = "resolved"
    SUPERSEDED = "superseded"


class ReviewCase(BaseModel):
    id: str
    project_id: str
    kind: str
    title: str
    details: dict[str, Any] = Field(default_factory=dict)
    status: ReviewStatus = ReviewStatus.OPEN
    resolution: dict[str, Any] | None = None
    created_at: str = Field(default_factory=_now)
    resolved_at: str | None = None


class RuleProposal(BaseModel):
    id: str
    project_id: str | None = None
    title: str
    condition: dict[str, Any]
    action: dict[str, Any]
    evidence_case_ids: list[str] = Field(default_factory=list)
    status: Literal["draft", "approved", "rejected"] = "draft"
    created_at: str = Field(default_factory=_now)


class ProductionRule(BaseModel):
    id: str
    title: str
    scope: Literal["project", "global"] = "project"
    project_id: str | None = None
    condition: dict[str, Any]
    action: dict[str, Any]
    enabled: bool = True
    source_proposal_id: str | None = None
    created_at: str = Field(default_factory=_now)


class EvidencePackage(BaseModel):
    project_id: str
    accepted: bool
    status: str
    checks: dict[str, bool] = Field(default_factory=dict)
    review_open_count: int = 0
    required_outputs: list[str] = Field(default_factory=list)
    output_results: dict[str, dict[str, Any]] = Field(default_factory=dict)
    artifacts: dict[str, Any] = Field(default_factory=dict)
    acceptance_failures: list[str] = Field(default_factory=list)
    provenance: list[dict[str, Any]] = Field(default_factory=list)
    generated_at: str = Field(default_factory=_now)


class ProductionMemory(BaseModel):
    project_id: str
    target_preferences: dict[str, Any] = Field(default_factory=dict)
    corrections: list[dict[str, Any]] = Field(default_factory=list)
    rule_ids: list[str] = Field(default_factory=list)
    updated_at: str = Field(default_factory=_now)
