"""Pipeline template contract.

A PipelineTemplate is a reusable, project-agnostic pipeline configuration.
Projects are created from templates via snapshot copy, so a template can evolve
without affecting existing projects.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from restudio.contracts.pipeline import InputSpec, PipelineConfig, T2TNodeConfig, T2XOutputConfig, X2TConfig


class PipelineTemplate(BaseModel):
    """Reusable pipeline configuration (no project_id / input / glossary_id)."""

    id: str
    name: str = Field(..., description="Display name for the template.")
    description: str = Field("", description="Optional human-readable description.")

    x2t: X2TConfig
    t2t: list[T2TNodeConfig] = Field(default_factory=list)
    pause_after_x2t: bool = Field(True)
    t2x: list[T2XOutputConfig] = Field(default_factory=list)

    created_at: str = ""
    updated_at: str = ""

    def to_pipeline_config(
        self,
        project_id: str,
        input_spec: InputSpec,
        glossary_id: str | None = None,
    ) -> PipelineConfig:
        """Materialise this template into a concrete project configuration."""
        return PipelineConfig(
            project_id=project_id,
            input=input_spec,
            glossary_id=glossary_id,
            x2t=self.x2t.model_copy(deep=True),
            t2t=[n.model_copy(deep=True) for n in self.t2t],
            pause_after_x2t=self.pause_after_x2t,
            t2x=[o.model_copy(deep=True) for o in self.t2x],
        )
