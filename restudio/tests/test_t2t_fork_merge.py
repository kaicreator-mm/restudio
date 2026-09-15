"""Tests for T2T fork/merge and node-level parallelism across variants."""

from __future__ import annotations

import os

import pytest

from restudio.contracts.pipeline import (
    InputSpec,
    PipelineConfig,
    T2TNodeConfig,
    T2XOutputConfig,
    X2TConfig,
)
from restudio.contracts.segment import SourceKind
from restudio.pipeline.events import EventType
from tests.conftest import make_config


def make_fork_config(project_id: str) -> PipelineConfig:
    return PipelineConfig(
        project_id=project_id,
        input=InputSpec(type=SourceKind.VIDEO, path="/fake/video.mp4"),
        glossary_id=None,
        x2t=X2TConfig(provider="mock", params={"diarization": False}),
        pause_after_x2t=False,
        t2t=[
            T2TNodeConfig(id="fork", provider="control", fork_to=["my", "th", "es"]),
            T2TNodeConfig(
                id="translate",
                provider="mock",
                params={},
            ),
            T2TNodeConfig(
                id="merge",
                provider="control",
                merge_from=["my", "th", "es"],
            ),
        ],
        t2x=[
            T2XOutputConfig(format="bilingual_srt_my", provider="subtitle", variant="my"),
            T2XOutputConfig(format="bilingual_srt_th", provider="subtitle", variant="th"),
            T2XOutputConfig(format="bilingual_srt_es", provider="subtitle", variant="es"),
        ],
    )


def make_multi_variant_config(project_id: str) -> PipelineConfig:
    """No merge: three variants flow directly to three T2X outputs."""
    return PipelineConfig(
        project_id=project_id,
        input=InputSpec(type=SourceKind.VIDEO, path="/fake/video.mp4"),
        glossary_id=None,
        x2t=X2TConfig(provider="mock", params={"diarization": False}),
        pause_after_x2t=False,
        t2t=[
            T2TNodeConfig(id="fork", provider="control", fork_to=["my", "th", "es"]),
            T2TNodeConfig(
                id="translate",
                provider="mock",
                params={},
            ),
        ],
        t2x=[
            T2XOutputConfig(format="bilingual_srt_my", provider="subtitle", variant="my"),
            T2XOutputConfig(format="bilingual_srt_th", provider="subtitle", variant="th"),
            T2XOutputConfig(format="bilingual_srt_es", provider="subtitle", variant="es"),
        ],
    )


@pytest.mark.asyncio
async def test_t2t_fork_merge_produces_three_language_srt(orch, stores, collector):
    projects, _ = stores
    projects.create("fork_merge", "demo")
    cfg = make_fork_config("fork_merge")

    await orch.run(cfg, collector)

    assert any(e.type == EventType.DONE for e in collector.events)

    # All three language artifacts produced.
    arts = projects.list_artifacts("fork_merge")
    assert "bilingual_srt_my" in arts
    assert "bilingual_srt_th" in arts
    assert "bilingual_srt_es" in arts

    # Each SRT contains its language prefix from the mock translator.
    for lang in ("my", "th", "es"):
        path = arts[f"bilingual_srt_{lang}"]
        assert os.path.exists(path)
        content = open(path, encoding="utf-8").read()
        assert f"[{lang}]" in content


@pytest.mark.asyncio
async def test_t2t_fork_without_merge_keeps_variants(orch, stores, collector):
    projects, _ = stores
    projects.create("fork_only", "demo")
    cfg = make_multi_variant_config("fork_only")

    await orch.run(cfg, collector)

    arts = projects.list_artifacts("fork_only")
    assert "bilingual_srt_my" in arts
    assert "bilingual_srt_th" in arts
    assert "bilingual_srt_es" in arts

    # No merge means each T2X reads its own variant directly.
    for lang in ("my", "th", "es"):
        path = arts[f"bilingual_srt_{lang}"]
        content = open(path, encoding="utf-8").read()
        assert f"[{lang}]" in content


@pytest.mark.asyncio
async def test_non_forked_pipeline_still_works(orch, stores, collector):
    """Backward compatibility: existing single-transcript pipeline unchanged."""
    projects, _ = stores
    projects.create("plain", "demo")
    cfg = make_config("plain", pause=False)

    await orch.run(cfg, collector)

    assert any(e.type == EventType.DONE for e in collector.events)
    assert projects.has_stage("plain", "t2t")
    assert projects.has_stage("plain", "x2t")


@pytest.mark.asyncio
async def test_resume_t2t_reloads_variants(orch, stores, collector):
    projects, _ = stores
    projects.create("resume_variants", "demo")
    cfg = make_fork_config("resume_variants")

    await orch.run(cfg, collector)
    from restudio.pipeline.events import Stage

    collector.events.clear()
    await orch.run(cfg, collector, start_stage=Stage.T2X)

    stages_started = [e.stage for e in collector.events if e.type == EventType.STAGE_START]
    assert Stage.T2X in stages_started
    assert Stage.X2T not in stages_started
    assert Stage.T2T not in stages_started
