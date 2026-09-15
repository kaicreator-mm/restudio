"""Tests for REST API endpoints added for the Web UI."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from restudio.contracts.segment import Segment, Transcript
from restudio.main import app


client = TestClient(app)


def test_pipeline_schema():
    r = client.get("/api/schema/pipeline")
    assert r.status_code == 200
    assert "PipelineConfig" in r.text or "project_id" in r.text


def test_create_and_get_project(tmp_path):
    # Use a temp root by overriding the dependency? The deps singleton uses the
    # default data dir, so we create a real project and clean it up afterwards.
    project_id = "api_test_proj"
    try:
        r = client.post("/api/projects", json={"project_id": project_id, "name": "API Test"})
        assert r.status_code == 200

        r = client.get(f"/api/projects/{project_id}")
        assert r.status_code == 200
        data = r.json()
        assert data["project"]["name"] == "API Test"
        assert data["config"] is None
    finally:
        client.delete(f"/api/projects/{project_id}")


def test_project_status_and_stage(tmp_path):
    from restudio.deps import projects

    project_id = "api_status_proj"
    try:
        projects.create(project_id, "Status Test")
        transcript = Transcript(
            source_kind="video",
            segments=[Segment(id="s0", text="hello", start_ms=0, end_ms=1000)],
        )
        projects.save_stage(project_id, "x2t", transcript)

        r = client.get(f"/api/projects/{project_id}/status")
        assert r.status_code == 200
        data = r.json()
        assert data["stages_completed"] == ["x2t"]
        assert data["current_stage"] == "t2t"

        r = client.get(f"/api/projects/{project_id}/stage/x2t")
        assert r.status_code == 200
        data = r.json()
        assert data["segments"][0]["text"] == "hello"
    finally:
        projects.delete_project(project_id)


def test_bulk_update_segments(tmp_path):
    from restudio.deps import projects

    project_id = "api_bulk_proj"
    try:
        projects.create(project_id, "Bulk Test")
        transcript = Transcript(
            source_kind="video",
            segments=[
                Segment(id="s0", text="hello", start_ms=0, end_ms=1000),
                Segment(id="s1", text="world", start_ms=1000, end_ms=2000),
            ],
        )
        projects.save_stage(project_id, "x2t", transcript)

        r = client.put(
            f"/api/projects/{project_id}/stage/x2t/segments",
            json={
                "segments": [
                    {"id": "s0", "text": "你好"},
                    {"id": "s1", "text": "世界", "meta": {"emotion": "calm"}},
                ]
            },
        )
        assert r.status_code == 200

        updated = projects.load_stage(project_id, "x2t", Transcript)
        assert updated.segments[0].text == "你好"
        assert updated.segments[1].text == "世界"
        assert updated.segments[1].meta["emotion"] == "calm"
    finally:
        projects.delete_project(project_id)


def test_download_artifact(tmp_path):
    from restudio.deps import projects

    project_id = "api_dl_proj"
    try:
        projects.create(project_id, "Download Test")
        artifact_path = Path(projects.workdir(project_id)) / "subtitles.srt"
        artifact_path.write_text("1\n00:00:00,000 --> 00:00:01,000\nhello\n", encoding="utf-8")
        projects.save_artifact(project_id, "bilingual_srt", str(artifact_path))

        r = client.get(f"/api/projects/{project_id}/artifacts/bilingual_srt/download")
        assert r.status_code == 200
        assert b"hello" in r.content
    finally:
        projects.delete_project(project_id)


def test_delete_project():
    project_id = "api_delete_proj"
    client.post("/api/projects", json={"project_id": project_id, "name": "To Delete"})
    r = client.delete(f"/api/projects/{project_id}")
    assert r.status_code == 200
    r = client.get(f"/api/projects/{project_id}")
    assert r.status_code == 404


def test_create_project_rejects_missing_input():
    r = client.post(
        "/api/projects",
        json={"project_id": "missing_input", "name": "Missing Input", "input_path": "/nonexistent/path.mp4"},
    )
    assert r.status_code == 400
    assert "does not exist" in r.json()["detail"]
