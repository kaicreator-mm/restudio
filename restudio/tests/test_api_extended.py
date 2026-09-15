"""Tests for new API endpoints: export, rerun, glossary-terms, run-log, and provider discovery."""

from __future__ import annotations

from pathlib import Path
import zipfile
from io import BytesIO

from fastapi.testclient import TestClient

from restudio.contracts.segment import Segment, Transcript
from restudio.contracts.glossary_template import GlossaryTemplate
from restudio.main import app


client = TestClient(app)


def _create_project(project_id: str):
    return client.post("/api/projects", json={"project_id": project_id, "name": "Test"})


def _delete_project(project_id: str):
    client.delete(f"/api/projects/{project_id}")


# ---- Provider discovery includes new providers ------------------------------

def test_provider_list_includes_new_providers():
    r = client.get("/api/providers")
    assert r.status_code == 200
    data = r.json()
    t2x = data["providers"]["t2x"]
    x2t = data["providers"]["x2t"]
    assert "ass_karaoke" in t2x
    assert "show_notes_llm" in t2x
    assert "highlights_llm" in t2x
    assert "text_input" in x2t
    assert "image_ocr" in x2t


# ---- Export zip -------------------------------------------------------------

def test_export_project_zip(tmp_path):
    from restudio.deps import projects

    project_id = "export_test"
    try:
        projects.create(project_id, "Export Test")
        artifact_path = Path(projects.workdir(project_id)) / "test.srt"
        artifact_path.write_text("test content", encoding="utf-8")
        projects.save_artifact(project_id, "bilingual_srt", str(artifact_path))

        r = client.get(f"/api/projects/{project_id}/export")
        assert r.status_code == 200
        assert r.headers["content-type"] == "application/zip"

        # Verify zip contents
        buf = BytesIO(r.content)
        with zipfile.ZipFile(buf, "r") as zf:
            names = zf.namelist()
            assert any("bilingual_srt" in n for n in names)
    finally:
        projects.delete_project(project_id)


def test_export_project_no_artifacts():
    from restudio.deps import projects

    project_id = "export_empty"
    try:
        projects.create(project_id, "Empty")
        r = client.get(f"/api/projects/{project_id}/export")
        assert r.status_code == 404
    finally:
        projects.delete_project(project_id)


# ---- Rerun endpoint ---------------------------------------------------------

def test_rerun_endpoint():
    from restudio.deps import projects

    project_id = "rerun_test"
    try:
        projects.create(project_id, "Rerun")
        transcript = Transcript(
            source_kind="video",
            segments=[Segment(id="s0", text="hello", start_ms=0, end_ms=1000)],
        )
        projects.save_stage(project_id, "x2t", transcript)
        projects.save_stage(project_id, "t2t", transcript)

        r = client.post(f"/api/projects/{project_id}/rerun", json={"stage": "t2x"})
        assert r.status_code == 200
        assert r.json()["start_stage"] == "t2x"

        r = client.post(f"/api/projects/{project_id}/rerun", json={"stage": "t2t"})
        assert r.status_code == 200
        assert r.json()["start_stage"] == "t2t"
    finally:
        projects.delete_project(project_id)


def test_rerun_invalid_stage():
    r = client.post("/api/projects/no_such/rerun", json={"stage": "x2t"})
    assert r.status_code == 404


def test_rerun_missing_upstream():
    from restudio.deps import projects

    project_id = "rerun_no_upstream"
    try:
        projects.create(project_id, "No Upstream")
        r = client.post(f"/api/projects/{project_id}/rerun", json={"stage": "t2t"})
        assert r.status_code == 400
        assert "X2T" in r.json()["detail"]
    finally:
        projects.delete_project(project_id)


# ---- Glossary terms ---------------------------------------------------------

def test_glossary_terms_endpoint():
    from restudio.deps import projects, glossaries

    project_id = "gloss_terms_test"
    glossary_id = "gt_gloss"
    try:
        glossaries.create(GlossaryTemplate(id=glossary_id, name="Test Glossary"))
        glossaries.upsert_term(glossary_id, "API", "接口")

        from restudio.contracts.pipeline import PipelineConfig

        config = PipelineConfig(
            project_id=project_id,
            input={"path": "x.mp4", "type": "video"},
            glossary_id=glossary_id,
            x2t={"provider": "mock"},
            t2t=[],
            t2x=[],
        )
        projects.create(project_id, "Glossary Terms Test", config=config)

        r = client.get(f"/api/projects/{project_id}/glossary-terms")
        assert r.status_code == 200
        data = r.json()
        assert data["glossary_id"] == glossary_id
        assert data["terms"]["API"] == "接口"
    finally:
        projects.delete_project(project_id)
        glossaries.delete(glossary_id)


# ---- Run log ----------------------------------------------------------------

def test_run_log_endpoint():
    from restudio.deps import projects

    project_id = "run_log_test"
    try:
        projects.create(project_id, "Run Log Test")
        projects.save_run_log(project_id, [
            {"type": "stage_start", "stage": "x2t", "message": "Started"},
            {"type": "stage_done", "stage": "x2t", "message": "Done"},
        ])

        r = client.get(f"/api/projects/{project_id}/run-log")
        assert r.status_code == 200
        data = r.json()
        assert len(data["events"]) == 2
        assert data["events"][0]["stage"] == "x2t"
    finally:
        projects.delete_project(project_id)


# ---- Stage data includes emotion / word_timestamps --------------------------

def test_stage_data_preserves_metadata():
    from restudio.deps import projects

    project_id = "stage_meta_test"
    try:
        projects.create(project_id, "Meta Test")
        transcript = Transcript(
            source_kind="video",
            segments=[
                Segment(
                    id="s0",
                    text="hello world",
                    start_ms=0,
                    end_ms=1000,
                    meta={
                        "source_text": "你好世界",
                        "emotion": "calm",
                        "word_timestamps": [(0, 300, "hello"), (400, 800, "world")],
                    },
                ),
            ],
        )
        projects.save_stage(project_id, "t2t", transcript)

        r = client.get(f"/api/projects/{project_id}/stage/t2t")
        assert r.status_code == 200
        data = r.json()
        seg = data["segments"][0]
        meta = seg["meta"]
        assert meta["source_text"] == "你好世界"
        assert meta["emotion"] == "calm"
        assert "word_timestamps" in meta
    finally:
        projects.delete_project(project_id)


# ---- Pipeline template routes (B5: frontend base path regression) -----------

def test_pipeline_templates_routes_exist():
    """The frontend calls /api/pipeline-templates... — the routes must exist there
    (the old frontend client hit /api/... and got 404s)."""
    template_id = "b5_route_test"
    try:
        r = client.post(
            "/api/pipeline-templates", json={"id": template_id, "name": "Route Test"}
        )
        assert r.status_code == 200

        r = client.get("/api/pipeline-templates")
        assert r.status_code == 200
        assert any(t["id"] == template_id for t in r.json()["templates"])

        r = client.get(f"/api/pipeline-templates/{template_id}")
        assert r.status_code == 200
        assert r.json()["template"]["id"] == template_id
    finally:
        client.delete(f"/api/pipeline-templates/{template_id}")
