from __future__ import annotations

import pytest
from pydantic import ValidationError

from restudio.contracts.pipeline import (
    InputSpec,
    PipelineConfig,
    T2TNodeConfig,
    T2XOutputConfig,
    X2TConfig,
)
from restudio.contracts.segment import Segment, SourceKind, Transcript
from restudio.contracts.vnext import (
    HarnessMaturity,
    HarnessOutputRequirement,
    ProductionPlan,
    TargetXSpecification,
)
from restudio.pipeline.orchestrator import _quality_review_required
from restudio.providers import registry
from restudio.vnext.evidence import build_evidence_package
from restudio.vnext.harness import choose_harness, compile_plan
from restudio.vnext.target_design import make_spec, new_session, refresh_session
from tests.conftest import make_config


def test_technical_localization_is_strong_candidate_with_exception_gate():
    harness = choose_harness("localized_video")
    assert harness.maturity == HarnessMaturity.STRONG_CANDIDATE
    assert harness.source_kinds == [SourceKind.VIDEO]
    assert {item.format for item in harness.output_requirements if item.required} == {
        "subtitle",
        "dubbed_video",
    }

    spec = TargetXSpecification(
        id="spec_technical",
        project_id="p1",
        target_type="localized_video",
        target_language="my-MM",
        accepted=True,
    )
    plan, config = compile_plan(
        project_id="p1",
        input_spec=InputSpec(type=SourceKind.VIDEO, path="/tmp/source.mp4"),
        spec=spec,
        harness=harness,
        glossary_id="technical_terms",
    )

    quality_gate = next(node for node in config.t2t if node.id == "quality_gate")
    assert quality_gate.provider == "quality_judge"
    assert quality_gate.review_if_quality_below == 3.5
    assert plan.required_outputs == ["subtitle", "dubbed_video"]
    assert config.glossary_id == "technical_terms"
    assert plan.pipeline_config["glossary_id"] == "technical_terms"

    providers = {output.format: output.provider for output in config.t2x}
    assert providers == {"subtitle": "subtitle", "dubbed_video": "cosyvoice2"}
    for provider_id in providers.values():
        assert provider_id is not None
        registry.get_t2x(provider_id)


def test_localized_video_harness_rejects_audio_source():
    spec = TargetXSpecification(
        id="spec_audio",
        project_id="p1",
        target_type="localized_video",
        target_language="my-MM",
        accepted=True,
    )
    with pytest.raises(ValueError, match="does not support source kind audio"):
        compile_plan(
            project_id="p1",
            input_spec=InputSpec(type=SourceKind.AUDIO, path="/tmp/source.wav"),
            spec=spec,
        )


def test_audio_source_does_not_offer_executable_localized_video():
    session = new_session("p1", SourceKind.AUDIO)
    proposal = next(item for item in session.proposals if item.target_type == "localized_video")
    assert proposal.available is False
    assert "video source" in (proposal.unavailable_reason or "")


def test_visual_summary_is_explicitly_unavailable_in_v030():
    session = new_session("p1", SourceKind.VIDEO)
    proposal = next(item for item in session.proposals if item.target_type == "visual_summary")
    assert proposal.available is False
    assert proposal.unavailable_reason

    with pytest.raises(ValueError, match="Formula"):
        make_spec(session, proposal.id)


def test_localized_video_requires_explicit_language_confirmation():
    session = new_session("p1", SourceKind.VIDEO)
    proposal = next(item for item in session.proposals if item.target_type == "localized_video")
    with pytest.raises(ValueError, match="Target language"):
        make_spec(session, proposal.id)


def test_explicit_language_captured_in_chat_survives_target_selection():
    session = new_session("p1", SourceKind.VIDEO)
    refresh_session(session, "Please localize this training video to Burmese.")
    proposal = next(item for item in session.proposals if item.target_type == "localized_video")

    spec = make_spec(session, proposal.id, target_language=None)

    assert spec.target_language == "my-MM"
    assert "desired_language" in session.intent.confirmed_fields


def test_pipeline_rejects_duplicate_execution_identities():
    with pytest.raises(ValidationError, match="T2X output formats must be unique"):
        PipelineConfig(
            project_id="p1",
            input=InputSpec(type=SourceKind.VIDEO, path="/tmp/a.mp4"),
            x2t=X2TConfig(provider="mock"),
            t2t=[T2TNodeConfig(id="one", provider="mock")],
            t2x=[
                T2XOutputConfig(format="same", provider="mock"),
                T2XOutputConfig(format="same", provider="mock"),
            ],
        )


def test_quality_review_is_fail_closed_when_score_missing():
    node = T2TNodeConfig(
        id="quality",
        provider="quality_judge",
        review_if_quality_below=3.5,
    )
    transcript = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[Segment(id="s1", text="translated")],
    )
    required, details = _quality_review_required(node, {"default": transcript})
    assert required is True
    assert details["reason"] == "quality_score_missing"


def test_quality_review_routes_low_scoring_segments():
    node = T2TNodeConfig(
        id="quality",
        provider="quality_judge",
        review_if_quality_below=3.5,
    )
    transcript = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[
            Segment(id="good", text="ok", meta={"quality_score": {"overall": 4.5}}),
            Segment(id="bad", text="bad", meta={"quality_score": {"overall": 2.5}}),
        ],
    )
    required, details = _quality_review_required(node, {"default": transcript})
    assert required is True
    assert details["reason"] == "quality_below_threshold"
    assert details["failing_segments"] == [
        {"variant": "default", "segment_id": "bad", "score": 2.5}
    ]


@pytest.mark.asyncio
async def test_t2x_partial_failure_is_not_completed_and_clears_stale_artifact(
    orch,
    stores,
    collector,
    tmp_path,
):
    projects, _ = stores
    project_id = "partial_t2x"
    projects.create(project_id, "partial")

    stale = tmp_path / "stale.txt"
    stale.write_text("old", encoding="utf-8")
    projects.save_artifact(project_id, "broken", str(stale))

    config = make_config(project_id, pause=False)
    config.t2x = [
        T2XOutputConfig(format="ok", provider="mock"),
        T2XOutputConfig(format="broken", provider="missing_provider"),
    ]

    await orch.run(config, collector)

    assert projects.get_project(project_id)["status"] == "partially_completed"
    results = projects.list_output_results(project_id)
    assert results["ok"]["status"] == "succeeded"
    assert results["broken"]["status"] == "failed"
    assert "broken" not in projects.list_artifact_meta(project_id)


def _plan(required: list[str]) -> ProductionPlan:
    return ProductionPlan(
        id="plan_1",
        project_id="p1",
        target_spec_id="spec_1",
        harness_id="h1",
        harness_version="1.0.0",
        pipeline_config={},
        output_requirements=[
            HarnessOutputRequirement(format=name, required=True) for name in required
        ],
    )


def _accepted_spec() -> TargetXSpecification:
    return TargetXSpecification(
        id="spec_1",
        project_id="p1",
        target_type="localized_video",
        target_language="my-MM",
        accepted=True,
    )


def _project(status: str, *, config: str = "{}") -> dict:
    return {"id": "p1", "status": status, "config": config}


def test_evidence_allows_optional_failure_when_required_output_passed(tmp_path):
    subtitle = tmp_path / "subtitle.srt"
    subtitle.write_text("1\n00:00:00,000 --> 00:00:01,000\ntext\n", encoding="utf-8")

    package = build_evidence_package(
        project=_project("partially_completed"),
        spec=_accepted_spec(),
        plan=_plan(["subtitle"]),
        open_reviews=[],
        artifacts={"subtitle": {"path": str(subtitle)}},
        output_results={
            "subtitle": {"status": "succeeded"},
            "optional_preview": {"status": "failed"},
        },
    )
    assert package.accepted is True
    assert package.acceptance_failures == []


def test_evidence_rejects_missing_required_output_even_if_project_says_completed(tmp_path):
    subtitle = tmp_path / "subtitle.srt"
    subtitle.write_text("subtitle", encoding="utf-8")

    package = build_evidence_package(
        project=_project("completed"),
        spec=_accepted_spec(),
        plan=_plan(["subtitle", "dubbed_video"]),
        open_reviews=[],
        artifacts={"subtitle": {"path": str(subtitle)}},
        output_results={
            "subtitle": {"status": "succeeded"},
            "dubbed_video": {"status": "failed"},
        },
    )
    assert package.accepted is False
    assert "required_outputs_succeeded" in package.acceptance_failures
    assert "required_artifacts_present" in package.acceptance_failures


def test_evidence_rejects_plan_that_does_not_match_latest_target_spec(tmp_path):
    subtitle = tmp_path / "subtitle.srt"
    subtitle.write_text("subtitle", encoding="utf-8")
    mismatched_spec = _accepted_spec().model_copy(update={"id": "spec_other"})

    package = build_evidence_package(
        project=_project("completed"),
        spec=mismatched_spec,
        plan=_plan(["subtitle"]),
        open_reviews=[],
        artifacts={"subtitle": {"path": str(subtitle)}},
        output_results={"subtitle": {"status": "succeeded"}},
    )

    assert package.accepted is False
    assert "plan_matches_target_spec" in package.acceptance_failures


def test_evidence_rejects_advanced_pipeline_drift_from_plan(tmp_path):
    subtitle = tmp_path / "subtitle.srt"
    subtitle.write_text("subtitle", encoding="utf-8")

    package = build_evidence_package(
        project=_project("completed", config='{"advanced": true}'),
        spec=_accepted_spec(),
        plan=_plan(["subtitle"]),
        open_reviews=[],
        artifacts={"subtitle": {"path": str(subtitle)}},
        output_results={"subtitle": {"status": "succeeded"}},
    )

    assert package.accepted is False
    assert "pipeline_matches_production_plan" in package.acceptance_failures
