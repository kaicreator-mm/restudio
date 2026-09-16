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
    HarnessMaturity,
    HarnessOutputRequirement,
    HarnessStep,
    ProductionPlan,
    ReviewMode,
    TargetXSpecification,
    TransformationHarness,
)


def _output(
    format: str,
    description: str,
    *acceptance: str,
    required: bool = True,
) -> HarnessOutputRequirement:
    return HarnessOutputRequirement(
        format=format,
        required=required,
        description=description,
        acceptance=list(acceptance),
    )


def _starter_harness(
    harness_id: str,
    name: str,
    target_type: str,
    t2t: list[HarnessStep],
    t2x: list[HarnessStep],
    outputs: list[HarnessOutputRequirement],
) -> TransformationHarness:
    return TransformationHarness(
        id=harness_id,
        version="1.1.0",
        name=name,
        description=f"Starter production harness for {name}",
        source_kinds=[SourceKind.VIDEO, SourceKind.AUDIO],
        target_type=target_type,
        steps=[HarnessStep(id="understand", stage="x2t", provider="faster_whisper")] + t2t + t2x,
        maturity=HarnessMaturity.STARTER,
        workflow=["understand source", "transform semantic content", "render target"],
        constraints=["Preserve source-grounded meaning; do not invent unsupported facts."],
        failure_patterns=["Source extraction incomplete", "Semantic transformation drifts from source"],
        recovery=["Return to the failed stage using persisted upstream output and re-run after correction."],
        output_requirements=outputs,
        acceptance=["source parsed", "target semantics preserved", "required outputs rendered"],
        evidence=["pipeline log", "review decisions", "output results", "artifact index"],
    )


def _harnesses() -> dict[str, TransformationHarness]:
    technical_localization = TransformationHarness(
        id="technical-video-localization",
        version="2.0.0",
        name="Technical Video → Localized Technical Video",
        description=(
            "v0.3 strong-candidate harness for technically faithful localization with terminology "
            "control, timing-aware translation, quality scoring and review by exception."
        ),
        source_kinds=[SourceKind.VIDEO],
        target_type="localized_video",
        maturity=HarnessMaturity.STRONG_CANDIDATE,
        steps=[
            HarnessStep(
                id="understand",
                stage="x2t",
                provider="faster_whisper",
                params={"diarization": True},
            ),
            HarnessStep(
                id="localize",
                stage="t2t",
                provider="llm",
                prompt=(
                    "Localize this technical instructional content faithfully for the target language. "
                    "Preserve procedural order, warnings, measurements, part names, model identifiers and "
                    "causal meaning. Use mandatory glossary terms exactly when supplied. Do not add advice, "
                    "facts or steps that are not supported by the source. Keep phrasing speakable within the "
                    "available timing while preferring correctness over stylistic creativity."
                ),
                params={
                    "target_lang": "",
                    "duration_constraint": True,
                    "refine": True,
                    "temperature": 0.2,
                },
            ),
            HarnessStep(
                id="quality_gate",
                stage="t2t",
                provider="quality_judge",
                prompt=(
                    "Judge as professional technical localization. Treat mistranslated warnings, numbers, "
                    "procedural order, identifiers and terminology as high-severity fidelity problems."
                ),
                params={"target_lang": "", "temperature": 0.1},
                review_if_quality_below=3.5,
            ),
            HarnessStep(id="subtitle", stage="t2x", provider="subtitle", output_format="subtitle"),
            HarnessStep(
                id="video",
                stage="t2x",
                provider="cosyvoice2",
                output_format="dubbed_video",
            ),
        ],
        workflow=[
            "transcribe and recover speaker/timing structure",
            "localize with glossary and duration constraints",
            "score fidelity, fluency and terminology consistency",
            "route low-quality segments to human review",
            "render subtitle and dubbed-video outputs in parallel",
            "accept only after required outputs and reviews satisfy Evidence",
        ],
        constraints=[
            "Source must be video for the current dubbed-video renderer.",
            "Target language must be explicitly confirmed.",
            "Technical warnings, measurements, identifiers and procedure order must remain source-grounded.",
            "Independent T2X failures must be recorded; a surviving sibling must not hide a failed required output.",
        ],
        failure_patterns=[
            "ASR loses a technical identifier or numeric value.",
            "Localization violates mandatory terminology or changes procedural meaning.",
            "Translated speech cannot fit the timing envelope.",
            "Subtitle succeeds while dubbed video fails, or vice versa.",
        ],
        recovery=[
            "Correct source transcript or glossary and resume from the persisted T2T boundary.",
            "Review quality-gate exceptions before continuing when policy requires it.",
            "Re-run only T2X after renderer/audio repair; never treat stale artifacts as new success.",
        ],
        output_requirements=[
            _output(
                "subtitle",
                "Reviewable localized subtitle artifact.",
                "artifact exists",
                "target-language text is derived from reviewed T2T output",
            ),
            _output(
                "dubbed_video",
                "Localized dubbed video artifact.",
                "artifact exists",
                "uses the target-language T2T result",
            ),
        ],
        acceptance=[
            "target language explicitly confirmed",
            "no unresolved review case",
            "all required outputs succeeded in the current T2X run",
            "required artifacts are indexed for the current run",
        ],
        evidence=[
            "target specification",
            "harness/version snapshot",
            "pipeline run log",
            "quality scores and review decisions",
            "current T2X output results",
            "artifact index",
        ],
        tags=["technical", "localization", "review-by-exception", "v0.3-strong-candidate"],
    )

    visual_summary = _starter_harness(
        "knowledge-to-visual-summary",
        "Knowledge Content → Visual Summary",
        "visual_summary",
        [
            HarnessStep(
                id="visual_brief",
                stage="t2t",
                provider="llm",
                prompt="Create a source-grounded visual brief with hierarchy and evidence links.",
            )
        ],
        [],
        [_output("visual_summary", "Rendered visual-summary asset.")],
    ).model_copy(
        update={
            "maturity": HarnessMaturity.BLOCKED,
            "executable": False,
            "blocked_reason": "Formula visual-production execution is not wired into the v0.3.0 runtime.",
            "steps": [
                HarnessStep(id="understand", stage="x2t", provider="faster_whisper"),
                HarnessStep(
                    id="visual_brief",
                    stage="t2t",
                    provider="llm",
                    prompt="Create a source-grounded visual brief with hierarchy and evidence links.",
                ),
            ],
        }
    )

    return {
        technical_localization.id: technical_localization,
        "course-to-notes": _starter_harness(
            "course-to-notes",
            "Course → Training Notes",
            "training_notes",
            [
                HarnessStep(
                    id="structure",
                    stage="t2t",
                    provider="llm",
                    prompt="Restructure the source as accurate training notes without inventing facts.",
                )
            ],
            [HarnessStep(id="notes", stage="t2x", provider="blog", output_format="blog_markdown")],
            [_output("blog_markdown", "Training-notes Markdown artifact.")],
        ),
        "repair-to-checklist": _starter_harness(
            "repair-to-checklist",
            "Repair Tutorial → Workshop Checklist",
            "workshop_checklist",
            [
                HarnessStep(
                    id="procedure",
                    stage="t2t",
                    provider="llm",
                    prompt="Extract source-grounded procedural steps, constraints and warnings.",
                )
            ],
            [HarnessStep(id="checklist", stage="t2x", provider="blog", output_format="blog_markdown")],
            [_output("blog_markdown", "Workshop-checklist Markdown artifact.")],
        ),
        "knowledge-video-to-article": _starter_harness(
            "knowledge-video-to-article",
            "Knowledge Video → Article",
            "article",
            [
                HarnessStep(
                    id="edit",
                    stage="t2t",
                    provider="llm",
                    prompt="Edit spoken content into a faithful article structure without unsupported additions.",
                )
            ],
            [HarnessStep(id="article", stage="t2x", provider="blog", output_format="blog_markdown")],
            [_output("blog_markdown", "Article Markdown artifact.")],
        ),
        visual_summary.id: visual_summary,
    }


HARNESS_CATALOG = _harnesses()


def list_harnesses() -> list[TransformationHarness]:
    return list(HARNESS_CATALOG.values())


def choose_harness(target_type: str) -> TransformationHarness:
    for harness in HARNESS_CATALOG.values():
        if harness.target_type == target_type:
            return harness
    raise KeyError(f"No harness registered for target_type={target_type!r}")


def compile_plan(
    *,
    project_id: str,
    input_spec: InputSpec,
    spec: TargetXSpecification,
    harness: TransformationHarness | None = None,
    glossary_id: str | None = None,
) -> tuple[ProductionPlan, PipelineConfig]:
    harness = harness or choose_harness(spec.target_type)
    if not harness.executable:
        raise ValueError(harness.blocked_reason or f"Harness {harness.id} is not executable")
    if input_spec.type not in harness.source_kinds:
        raise ValueError(f"Harness {harness.id} does not support source kind {input_spec.type.value}")
    if harness.target_type != spec.target_type:
        raise ValueError("Harness target does not match Target X specification")
    if spec.target_type == "localized_video" and not spec.target_language:
        raise ValueError("Localized-video production requires an explicitly confirmed target language")

    x2t_steps = [step for step in harness.steps if step.stage == "x2t" and step.enabled]
    if len(x2t_steps) != 1:
        raise ValueError("Harness must compile to exactly one enabled X2T step")
    x2t_step = x2t_steps[0]
    x2t = X2TConfig(provider=x2t_step.provider, params=dict(x2t_step.params))

    enabled_t2t_steps = [step for step in harness.steps if step.stage == "t2t" and step.enabled]
    last_t2t_id = enabled_t2t_steps[-1].id if enabled_t2t_steps else None
    warnings: list[str] = []
    if spec.review_mode == ReviewMode.SAMPLED:
        warnings.append("Sampled review is not yet a separate runtime mode; v0.3 uses exception thresholds.")

    t2t: list[T2TNodeConfig] = []
    for step in enabled_t2t_steps:
        params = dict(step.params)
        if spec.target_language and not params.get("target_lang"):
            params["target_lang"] = spec.target_language

        review = step.review
        threshold: float | None = None
        if spec.review_mode == ReviewMode.HUMAN_APPROVAL and step.id == last_t2t_id:
            review = True
        elif spec.review_mode in {ReviewMode.EXCEPTION_ONLY, ReviewMode.SAMPLED}:
            threshold = step.review_if_quality_below

        t2t.append(
            T2TNodeConfig(
                id=step.id,
                provider=step.provider,
                prompt=step.prompt,
                review=review,
                review_if_quality_below=threshold,
                params=params,
            )
        )

    t2x: list[T2XOutputConfig] = []
    for step in harness.steps:
        if step.stage != "t2x" or not step.enabled:
            continue
        params = dict(step.params)
        if spec.target_language and not params.get("target_lang"):
            params["target_lang"] = spec.target_language
        t2x.append(
            T2XOutputConfig(
                format=step.output_format or step.id,
                provider=step.provider,
                prompt=step.prompt,
                target_lang=spec.target_language,
                params=params,
            )
        )

    compiled_outputs = {output.format for output in t2x}
    required_outputs = {item.format for item in harness.output_requirements if item.required}
    missing_required = sorted(required_outputs - compiled_outputs)
    if missing_required:
        raise ValueError(f"Harness required outputs are not compiled: {missing_required}")

    config = PipelineConfig(
        project_id=project_id,
        input=input_spec,
        glossary_id=glossary_id,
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
        output_requirements=[item.model_copy(deep=True) for item in harness.output_requirements],
        acceptance_criteria=list(harness.acceptance),
        warnings=warnings,
    )
    return plan, config
