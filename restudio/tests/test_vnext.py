from __future__ import annotations

import pytest

from fastapi import HTTPException
from restudio.contracts.pipeline import InputSpec, T2TNodeConfig
from restudio.contracts.segment import Segment, SourceKind, Transcript
from restudio.contracts.vnext import ContentIR, HumanIntent, ProductionPlan, TargetXSpecification
from restudio.pipeline.events import EventType
from restudio.projects.store import ProjectStore, validate_safe_id
from restudio.api import vnext as vnext_api
from restudio.vnext.store import VNextStore
from restudio.vnext.harness import choose_harness, compile_plan, list_harnesses
from restudio.vnext.target_design import new_session, proposals_for, update_intent_from_chat
from tests.conftest import make_config


def test_content_ir_roundtrip_is_lossless():
    src = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[Segment(id="s1", text="hello", start_ms=0, end_ms=1000, meta={"x": 1})],
        meta={"course": "demo"},
    )
    assert ContentIR.from_transcript(src).to_transcript() == src


def test_target_design_does_not_infer_language_from_myanmar_audience():
    intent = update_intent_from_chat(HumanIntent(), "给缅甸维修技师培训用")
    assert intent.purpose == "training"
    assert intent.audience == "technician"
    assert intent.desired_language is None


def test_target_design_accepts_explicit_language():
    intent = update_intent_from_chat(HumanIntent(), "做成缅语培训版本")
    assert intent.desired_language == "my-MM"


def test_harness_catalog_has_initial_strong_candidates():
    targets = {h.target_type for h in list_harnesses()}
    assert {"localized_video", "training_notes", "workshop_checklist", "article", "visual_summary"} <= targets


def test_harness_compiles_to_fixed_pipeline():
    spec = TargetXSpecification(
        id="spec_1", project_id="p1", target_type="localized_video", target_language="my-MM"
    )
    plan, cfg = compile_plan(
        project_id="p1",
        input_spec=InputSpec(type=SourceKind.VIDEO, path="/tmp/a.mp4"),
        spec=spec,
        harness=choose_harness("localized_video"),
    )
    assert cfg.x2t.provider
    assert cfg.t2t
    assert cfg.t2x
    assert plan.pipeline_config["project_id"] == "p1"
    assert all(n.params.get("target_lang") == "my-MM" for n in cfg.t2t)


def test_compile_plan_rejects_cross_project_target_specification():
    # A draft spec may be compiled for preview, but never into another
    # project's production plan, even if target type and source kind match.
    foreign = TargetXSpecification(
        id="spec_from_other_project",
        project_id="project_b",
        target_type="localized_video",
        target_language="my-MM",
        accepted=False,
    )
    with pytest.raises(ValueError, match="belongs to another project"):
        compile_plan(
            project_id="project_a",
            input_spec=InputSpec(type=SourceKind.VIDEO, path="/tmp/a.mp4"),
            spec=foreign,
            harness=choose_harness("localized_video"),
        )




def test_unaccepted_target_preview_does_not_arm_run_config(tmp_path, monkeypatch):
    project_store = ProjectStore(root=tmp_path / "projects")
    project_store.create("draft_p", "Draft only", make_config("draft_p", pause=False))
    original = project_store.get_config("draft_p").model_dump(mode="json")
    metadata_store = VNextStore(path=tmp_path / "vnext.sqlite")
    session = new_session("draft_p", SourceKind.VIDEO)
    metadata_store.put_design(session)
    monkeypatch.setattr(vnext_api, "projects", project_store)
    monkeypatch.setattr(vnext_api, "vnext_store", metadata_store)
    proposal = next(p for p in session.proposals if p.target_type == "localized_video")

    # Direct API caller cannot convert a draft into a runnable /ws/run pipeline.
    with pytest.raises(HTTPException) as rejected:
        vnext_api.select_target(
            session.id,
            vnext_api.SelectTarget(
                proposal_id=proposal.id, target_language="my-MM", save_pipeline=True,
            ),
        )
    assert rejected.value.status_code == 409
    assert project_store.get_config("draft_p").model_dump(mode="json") == original
    assert metadata_store.list("target_spec", TargetXSpecification) == []
    assert metadata_store.list("production_plan", ProductionPlan) == []

    # Default selection stays preview-only and may persist a draft plan record,
    # without overwriting the live project execution configuration.
    assert vnext_api.SelectTarget(proposal_id=proposal.id).save_pipeline is False
    preview = vnext_api.select_target(
        session.id,
        vnext_api.SelectTarget(proposal_id=proposal.id, target_language="my-MM"),
    )
    assert preview["spec"]["accepted"] is False
    assert preview["pipeline"]["t2t"][0]["params"]["target_lang"] == "my-MM"
    assert project_store.get_config("draft_p").model_dump(mode="json") == original
    assert len(metadata_store.list("production_plan", ProductionPlan)) == 1

def test_safe_project_id_rejects_path_traversal(tmp_path):
    store = ProjectStore(root=tmp_path)
    with pytest.raises(ValueError):
        store.workdir("../escape")
    with pytest.raises(ValueError):
        validate_safe_id("a/b")


@pytest.mark.asyncio
async def test_t2t_review_persists_output_and_resume_skips_review_node(orch, stores, collector):
    projects, _ = stores
    projects.create("review_resume", "demo")
    cfg = make_config("review_resume", pause=False)
    cfg.t2t = [
        T2TNodeConfig(id="review_me", provider="mock", review=True, params={}),
        T2TNodeConfig(id="after_review", provider="mock", params={}),
    ]

    await orch.run(cfg, collector)
    assert projects.has_stage("review_resume", "t2t")
    checkpoint = projects.load_checkpoint("review_resume", "t2t_review")
    assert checkpoint and checkpoint["node_id"] == "review_me"
    assert checkpoint["next_index"] == 1
    assert any(e.type == EventType.REVIEW_REQUIRED for e in collector.events)

    collector.events.clear()
    await orch.run(cfg, collector, resume_past_pause=True)
    assert any(e.type == EventType.DONE for e in collector.events)
    assert not any(e.type == EventType.REVIEW_REQUIRED for e in collector.events)
    assert projects.load_checkpoint("review_resume", "t2t_review") is None


def test_session_proposals_are_ranked_for_training():
    s = new_session("p1", SourceKind.VIDEO)
    s.intent = update_intent_from_chat(s.intent, "training for technicians in workshop")
    ps = proposals_for(s.intent, SourceKind.VIDEO)
    assert ps[0].target_type in {"training_notes", "workshop_checklist"}
