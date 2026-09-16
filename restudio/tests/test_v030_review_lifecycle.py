from __future__ import annotations

from restudio.contracts.segment import Segment, SourceKind, Transcript
from restudio.contracts.vnext import ReviewCase, ReviewStatus
from restudio.projects.store import ProjectStore
from restudio.vnext.store import VNextStore


def _review(review_id: str, project_id: str, node_id: str, status=ReviewStatus.OPEN) -> ReviewCase:
    return ReviewCase(
        id=review_id,
        project_id=project_id,
        kind="t2t_node",
        title=f"Review {node_id}",
        details={"node_id": node_id},
        status=status,
    )


def test_supersede_open_reviews_closes_only_open_cases(tmp_path):
    store = VNextStore(path=tmp_path / "vnext.db")
    store.put_review(_review("r1", "p1", "quality_gate"))
    store.put_review(_review("r2", "p1", "translate"))
    store.put_review(_review("r3", "p1", "old", ReviewStatus.RESOLVED))

    changed = store.supersede_open_reviews("p1", superseded_by_spec_id="spec_new")

    assert set(changed) == {"r1", "r2"}
    reviews = {review.id: review for review in store.list_reviews("p1")}
    assert reviews["r1"].status == ReviewStatus.SUPERSEDED
    assert reviews["r2"].status == ReviewStatus.SUPERSEDED
    assert reviews["r1"].resolution == {
        "reason": "target_reselected",
        "superseded_by_spec_id": "spec_new",
    }
    assert reviews["r3"].status == ReviewStatus.RESOLVED


def test_resume_guard_tracks_current_checkpoint_review(monkeypatch, tmp_path):
    from restudio import main

    projects = ProjectStore(root=tmp_path / "projects")
    projects.create("p1", "P1")
    projects.save_checkpoint(
        "p1",
        "t2t_review",
        {"node_id": "quality_gate", "next_index": 2, "variants": {}},
    )

    vnext = VNextStore(path=tmp_path / "vnext.db")
    vnext.put_review(_review("matching", "p1", "quality_gate"))
    vnext.put_review(_review("other_node", "p1", "translate"))

    monkeypatch.setattr(main, "project_store", projects)
    monkeypatch.setattr(main, "vnext_store", vnext)

    assert main._blocking_review_ids("p1") == ["matching"]

    matching = next(review for review in vnext.list_reviews("p1") if review.id == "matching")
    matching.status = ReviewStatus.RESOLVED
    vnext.put_review(matching)
    assert main._blocking_review_ids("p1") == []


def test_resume_checkpoint_refreshes_from_human_edited_stage(monkeypatch, tmp_path):
    from restudio import main

    projects = ProjectStore(root=tmp_path / "projects")
    projects.create("p1", "P1")
    original = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[Segment(id="s1", text="machine draft", start_ms=0, end_ms=1000)],
    )
    projects.save_stage("p1", "t2t", original)
    projects.save_checkpoint(
        "p1",
        "t2t_review",
        {
            "node_id": "quality_gate",
            "next_index": 2,
            "variants": {"default": original.model_dump(mode="json")},
        },
    )
    projects.update_segment("p1", "t2t", "s1", text="human corrected")

    monkeypatch.setattr(main, "project_store", projects)
    main._refresh_review_checkpoint_variants("p1")

    checkpoint = projects.load_checkpoint("p1", "t2t_review")
    assert checkpoint is not None
    assert checkpoint["variants"]["default"]["segments"][0]["text"] == "human corrected"
