from __future__ import annotations

from uuid import uuid4

from restudio.contracts.pipeline import (
    InputSpec,
    PipelineConfig,
    T2TNodeConfig,
    T2XOutputConfig,
    X2TConfig,
)
from restudio.contracts.segment import SourceKind
from restudio.contracts.vnext import (
    HarnessStep,
    ProductionPlan,
    TargetXSpecification,
    TransformationHarness,
)


def _harnesses() -> dict[str, TransformationHarness]:
    def h(hid: str, name: str, target: str, t2t: list[HarnessStep], t2x: list[HarnessStep]):
        return TransformationHarness(
            id=hid,
            version="1.0.0",
            name=name,
            description=f"Professional starter harness for {name}",
            source_kinds=[SourceKind.VIDEO, SourceKind.AUDIO],
            target_type=target,
            steps=[HarnessStep(id="understand", stage="x2t", provider="faster_whisper")]
            + t2t + t2x,
            acceptance=["source parsed", "target semantics preserved", "outputs rendered"],
            evidence=["pipeline log", "review decisions", "artifact index"],
        )

    return {
        "technical-video-localization": h(
            "technical-video-localization", "Technical Video → Localized Video", "localized_video",
            [HarnessStep(id="localize", stage="t2t", provider="llm", params={"target_lang": ""}, review=True)],
            [HarnessStep(id="subtitle", stage="t2x", provider="subtitle", output_format="subtitle"),
             HarnessStep(id="video", stage="t2x", provider="dubbed_video", output_format="dubbed_video")],
        ),
        "course-to-notes": h(
            "course-to-notes", "Course → Training Notes", "training_notes",
            [HarnessStep(id="structure", stage="t2t", provider="llm", prompt="Restructure as accurate training notes." )],
            [HarnessStep(id="notes", stage="t2x", provider="blog", output_format="blog_markdown")],
        ),
        "repair-to-checklist": h(
            "repair-to-checklist", "Repair Tutorial → Workshop Checklist", "workshop_checklist",
            [HarnessStep(id="procedure", stage="t2t", provider="llm", prompt="Extract procedural steps, constraints and warnings." )],
            [HarnessStep(id="checklist", stage="t2x", provider="blog", output_format="blog_markdown")],
        ),
        "knowledge-video-to-article": h(
            "knowledge-video-to-article", "Knowledge Video → Article", "article",
            [HarnessStep(id="edit", stage="t2t", provider="llm", prompt="Edit spoken content into a faithful article structure." )],
            [HarnessStep(id="article", stage="t2x", provider="blog", output_format="blog_markdown")],
        ),
        "knowledge-to-visual-summary": h(
            "knowledge-to-visual-summary", "Knowledge Content → Visual Summary", "visual_summary",
            [HarnessStep(id="visual_brief", stage="t2t", provider="llm", prompt="Create a grounded visual brief." )],
            [HarnessStep(id="summary", stage="t2x", provider="blog", output_format="blog_markdown")],
        ),
    }


HARNESS_CATALOG = _harnesses()


def list_harnesses() -> list[TransformationHarness]:
    return list(HARNESS_CATALOG.values())


def choose_harness(target_type: str) -> TransformationHarness:
    for h in HARNESS_CATALOG.values():
        if h.target_type == target_type:
            return h
    raise KeyError(f"No harness registered for target_type={target_type!r}")


def compile_plan(
    *, project_id: str, input_spec: InputSpec, spec: TargetXSpecification,
    harness: TransformationHarness | None = None,
) -> tuple[ProductionPlan, PipelineConfig]:
    # A plan is project-scoped: a supplied Target X decision belongs to
    # exactly the same project as the plan we are about to compile. Draft
    # preview remains allowed; this check is independent of accepted state.
    if spec.project_id != project_id:
        raise ValueError("Target X specification belongs to another project")
    harness = harness or choose_harness(spec.target_type)
    if input_spec.type not in harness.source_kinds:
        raise ValueError(f"Harness {harness.id} does not support source kind {input_spec.type.value}")
    if harness.target_type != spec.target_type:
        raise ValueError("Harness target does not match Target X specification")

    x2t_steps = [s for s in harness.steps if s.stage == "x2t" and s.enabled]
    if len(x2t_steps) != 1:
        raise ValueError("Harness must compile to exactly one enabled X2T step")
    x2t_step = x2t_steps[0]
    x2t = X2TConfig(provider=x2t_step.provider, params=dict(x2t_step.params))

    t2t: list[T2TNodeConfig] = []
    for s in harness.steps:
        if s.stage != "t2t" or not s.enabled:
            continue
        params = dict(s.params)
        if spec.target_language and not params.get("target_lang"):
            params["target_lang"] = spec.target_language
        t2t.append(T2TNodeConfig(
            id=s.id,
            provider=s.provider,
            prompt=s.prompt,
            review=s.review or spec.review_mode.value == "human_approval",
            params=params,
        ))

    t2x: list[T2XOutputConfig] = []
    for s in harness.steps:
        if s.stage != "t2x" or not s.enabled:
            continue
        params = dict(s.params)
        if spec.target_language and not params.get("target_lang"):
            params["target_lang"] = spec.target_language
        t2x.append(T2XOutputConfig(
            format=s.output_format or s.id,
            provider=s.provider,
            prompt=s.prompt,
            target_lang=spec.target_language,
            params=params,
        ))

    config = PipelineConfig(
        project_id=project_id,
        input=input_spec,
        x2t=x2t,
        t2t=t2t,
        pause_after_x2t=False,
        t2x=t2x,
    )
    plan = ProductionPlan(
        id=f"plan_{uuid4().hex[:12]}",
        project_id=project_id,
        target_spec_id=spec.id,
        harness_id=harness.id,
        harness_version=harness.version,
        pipeline_config=config.model_dump(mode="json"),
    )
    return plan, config
