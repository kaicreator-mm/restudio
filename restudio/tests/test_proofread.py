"""Tests for proofreading writeback endpoint."""

from __future__ import annotations

import pytest
import uuid

from fastapi.testclient import TestClient

from restudio.contracts.pipeline import PipelineConfig
from restudio.contracts.segment import Segment, SourceKind, Transcript
from restudio.main import app


@pytest.fixture
def client():
    return TestClient(app)


def test_proofread_segment_updates_text(client: TestClient, tmp_path):
    project_id = "proofread_test"
    # Create project
    client.post("/api/projects", json={"project_id": project_id, "name": "Test"})

    # Save a stage transcript
    from restudio.deps import projects

    transcript = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[Segment(id="s0", text="hello", start_ms=0, end_ms=1000)],
    )
    projects.save_stage(project_id, "x2t", transcript)

    # Update segment
    resp = client.put(
        f"/api/projects/{project_id}/stage/x2t/segment/s0",
        json={"text": "corrected"},
    )
    assert resp.status_code == 200

    updated = projects.load_stage(project_id, "x2t", Transcript)
    assert updated.segments[0].text == "corrected"


def test_proofread_segment_writes_glossary_term(client: TestClient):
    project_id = "proofread_glossary_wb"
    from restudio.deps import glossaries, projects

    from restudio.contracts.glossary_template import GlossaryTemplate
    glossary_id = f"g1_wb_{uuid.uuid4().hex[:8]}"
    glossaries.create(GlossaryTemplate(id=glossary_id, name="Test Glossary"))
    config = PipelineConfig(
        project_id=project_id,
        input={"path": "x.mp4", "type": "video"},
        glossary_id=glossary_id,
        x2t={"provider": "mock"},
        t2t=[],
        t2x=[],
    )
    projects.create(project_id, "Test", config=config)

    transcript = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[Segment(id="s0", text="API", start_ms=0, end_ms=1000)],
    )
    projects.save_stage(project_id, "t2t", transcript)

    resp = client.put(
        f"/api/projects/{project_id}/stage/t2t/segment/s0",
        json={"text": "接口", "glossary_source": "API", "glossary_target": "接口"},
    )
    assert resp.status_code == 200

    terms = glossaries.get_terms(glossary_id)
    assert terms.get("API") == "接口"
