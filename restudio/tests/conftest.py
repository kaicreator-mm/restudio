"""Test fixtures: isolated temp stores + a mock-only pipeline config.

The whole point: the spine runs end-to-end with ZERO heavy deps via the 'mock'
providers. Keep these green while implementing real providers.
"""

from __future__ import annotations

import pytest

from restudio.contracts.pipeline import (
    InputSpec,
    PipelineConfig,
    T2TNodeConfig,
    T2XOutputConfig,
    X2TConfig,
)
from restudio.contracts.segment import SourceKind
from restudio.glossary.store import GlossaryStore
from restudio.pipeline.orchestrator import Orchestrator
from restudio.projects.db import connect
from restudio.projects.store import ProjectStore


@pytest.fixture()
def stores(tmp_path):
    conn = connect(tmp_path / "test.db")
    projects = ProjectStore(root=tmp_path / "projects")
    glossaries = GlossaryStore(conn=conn)
    return projects, glossaries


@pytest.fixture()
def orch(stores):
    projects, glossaries = stores
    return Orchestrator(projects, glossaries)


def make_config(project_id: str, *, pause: bool, glossary_id: str | None = None) -> PipelineConfig:
    return PipelineConfig(
        project_id=project_id,
        input=InputSpec(type=SourceKind.VIDEO, path="/fake/video.mp4"),
        glossary_id=glossary_id,
        x2t=X2TConfig(provider="mock", params={"diarization": True}),
        t2t=[T2TNodeConfig(id="translate", provider="mock", params={"target_lang": "zh-CN"})],
        pause_after_x2t=pause,
        t2x=[
            T2XOutputConfig(format="mock_txt", provider="mock"),
            T2XOutputConfig(format="bilingual_srt", provider="subtitle"),
        ],
    )


@pytest.fixture()
def collector():
    events = []

    async def emit(ev):
        events.append(ev)

    emit.events = events  # type: ignore[attr-defined]
    return emit
