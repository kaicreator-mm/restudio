"""Orchestrator tests — the spine must run end-to-end on mocks."""

from __future__ import annotations

import os

import pytest

from restudio.contracts.pipeline import T2TNodeConfig
from restudio.contracts.segment import SourceKind, Transcript
from restudio.pipeline import orchestrator as orch_mod
from restudio.pipeline.events import EventType, Stage
from restudio.pipeline.orchestrator import _aggregate_llm_stats
from tests.conftest import make_config


@pytest.mark.asyncio
async def test_full_run_without_pause(orch, stores, collector):
    projects, _ = stores
    projects.create("p1", "demo")
    cfg = make_config("p1", pause=False)

    await orch.run(cfg, collector)

    types = [e.type for e in collector.events]
    assert EventType.DONE in types
    # both parallel outputs produced artifacts
    arts = projects.list_artifacts("p1")
    assert "mock_txt" in arts and "bilingual_srt" in arts
    assert os.path.exists(arts["mock_txt"])
    assert os.path.exists(arts["bilingual_srt"])  # real SRT built from timed mock segments
    assert projects.get_project("p1")["status"] == "completed"


@pytest.mark.asyncio
async def test_pause_after_x2t_halts(orch, stores, collector):
    projects, _ = stores
    projects.create("p2", "demo")
    cfg = make_config("p2", pause=True)

    await orch.run(cfg, collector)

    types = [e.type for e in collector.events]
    assert EventType.PAUSED in types
    assert EventType.DONE not in types
    # x2t output persisted; t2t not run yet
    assert projects.has_stage("p2", "x2t")
    assert not projects.has_stage("p2", "t2t")


@pytest.mark.asyncio
async def test_resume_past_pause_then_finishes(orch, stores, collector):
    projects, _ = stores
    projects.create("p3", "demo")
    cfg = make_config("p3", pause=True)

    await orch.run(cfg, collector)              # stops at pause
    await orch.run(cfg, collector, resume_past_pause=True)  # continues

    assert any(e.type == EventType.DONE for e in collector.events)
    assert projects.has_stage("p3", "t2t")
    assert projects.get_project("p3")["status"] == "completed"


@pytest.mark.asyncio
async def test_glossary_is_injected(orch, stores, collector):
    projects, glossaries = stores
    projects.create("p4", "demo")
    from restudio.contracts.glossary_template import GlossaryTemplate
    glossaries.create(GlossaryTemplate(id="g1", name="main"))
    glossaries.upsert_term("g1", "Apple Silicon", "Apple 芯片")
    cfg = make_config("p4", pause=False, glossary_id="g1")

    await orch.run(cfg, collector)

    # mock t2t applies glossary as literal swap -> the term must appear translated
    srt_path = projects.list_artifacts("p4")["mock_txt"]
    content = open(srt_path, encoding="utf-8").read()
    assert "Apple 芯片" in content
    assert "Apple Silicon" not in content
    assert projects.get_project("p4")["status"] == "completed"


@pytest.mark.asyncio
async def test_single_stage_rerun_uses_saved_upstream(orch, stores, collector):
    projects, _ = stores
    projects.create("p5", "demo")
    cfg = make_config("p5", pause=False)
    await orch.run(cfg, collector)

    # re-run only T2X; must reuse saved x2t+t2t, not recompute from scratch
    collector.events.clear()
    await orch.run(cfg, collector, start_stage=Stage.T2X)
    stages_started = [e.stage for e in collector.events if e.type == EventType.STAGE_START]
    assert Stage.T2X in stages_started
    assert Stage.X2T not in stages_started


@pytest.mark.asyncio
async def test_review_node_pauses_pipeline(orch, stores, collector):
    projects, _ = stores
    projects.create("review_pause", "demo")
    cfg = make_config("review_pause", pause=False)
    cfg.t2t.insert(0, T2TNodeConfig(
        id="glossary", provider="llm", prompt="extract terms", review=True, params={"llm_backend": "mock"}
    ))
    await orch.run(cfg, collector)
    assert any(e.type == EventType.REVIEW_REQUIRED for e in collector.events)
    assert not any(e.type == EventType.DONE for e in collector.events)
    assert projects.get_project("review_pause")["status"] == "paused"


# ---- D7: cost observability ---------------------------------------------------


class _StatsT2T:
    """Fake LLM-class provider that reports token usage like LLMT2T does."""

    def process(self, transcript, prompt, params, glossary_terms, on_progress):
        out = transcript.model_copy(deep=True)
        out.meta["_stats_llm"] = {
            "calls": 2, "prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140,
        }
        return out


def test_aggregate_llm_stats_sums_across_variants():
    def var(stats):
        return Transcript(source_kind=SourceKind.TEXT, segments=[], meta={"_stats_llm": stats})

    a = var({"calls": 1, "prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15})
    b = var({"calls": 2, "prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30})
    plain = Transcript(source_kind=SourceKind.TEXT, segments=[])
    assert _aggregate_llm_stats({"a": a, "b": b, "plain": plain}) == {
        "calls": 3, "prompt_tokens": 30, "completion_tokens": 15, "total_tokens": 45,
    }
    assert _aggregate_llm_stats({"plain": plain}) is None


@pytest.mark.asyncio
async def test_t2t_stage_done_carries_llm_stats(orch, stores, collector, monkeypatch):
    projects, _ = stores
    projects.create("stats", "demo")
    cfg = make_config("stats", pause=False)
    monkeypatch.setattr(orch_mod.registry, "get_t2t", lambda provider: _StatsT2T())

    await orch.run(cfg, collector)

    done = [
        e for e in collector.events
        if e.type == EventType.STAGE_DONE and e.stage == Stage.T2T
    ]
    assert len(done) == 1
    assert done[0].data["stats"] == {
        "calls": 2, "prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140,
    }
    assert projects.get_project("stats")["status"] == "completed"


@pytest.mark.asyncio
async def test_mock_spine_emits_no_stats(orch, stores, collector):
    projects, _ = stores
    projects.create("nostats", "demo")
    cfg = make_config("nostats", pause=False)

    await orch.run(cfg, collector)

    done = [
        e for e in collector.events
        if e.type == EventType.STAGE_DONE and e.stage == Stage.T2T
    ]
    assert done and all("stats" not in e.data for e in done)
