"""Tests for the quality_judge T2T provider (C2)."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from restudio.contracts.segment import Segment, Transcript
from restudio.media.llm import MockLLMAdapter
from restudio.providers.t2t.quality_judge import QualityJudgeT2T


def _transcript():
    return Transcript(
        source_kind="video",
        segments=[
            Segment(id="s0", text="你好，世界", meta={"source_text": "hello world"}),
            Segment(id="s1", text="性能惊人", meta={"source_text": "GPU performance is amazing"}),
        ],
    )


@patch("restudio.providers.t2t.quality_judge.get_llm_adapter")
def test_judge_writes_scores_without_touching_text(mock_get_adapter):
    mock_get_adapter.return_value = MockLLMAdapter(responses=[json.dumps([
        {"id": "s0", "fidelity": 5, "fluency": 4, "term_consistency": 5, "issues": []},
        {"id": "s1", "fidelity": 3, "fluency": 4, "term_consistency": 2,
         "issues": ["'GPU' not translated per glossary"]},
    ])])

    out = QualityJudgeT2T().process(_transcript(), None, {"llm_backend": "mock"}, None, lambda *_: None)

    assert out.segments[0].text == "你好，世界"  # text never altered
    assert out.segments[0].meta["quality_score"] == {
        "fidelity": 5.0, "fluency": 4.0, "term_consistency": 5.0, "overall": 4.7,
    }
    assert out.segments[0].meta["quality_issues"] == []
    assert out.segments[1].meta["quality_score"]["overall"] == 3.0
    assert out.segments[1].meta["quality_issues"] == ["'GPU' not translated per glossary"]


@patch("restudio.providers.t2t.quality_judge.get_llm_adapter")
def test_judge_marks_segments_without_scores_as_incomplete(mock_get_adapter):
    """Fail closed: a missing score routes to review, never silently passes."""
    mock_get_adapter.return_value = MockLLMAdapter(responses=[json.dumps([
        {"id": "s0", "fidelity": 4, "fluency": 5, "term_consistency": 4, "issues": []},
        {"id": "s1"},  # no scores at all
    ])])

    out = QualityJudgeT2T().process(_transcript(), None, {"llm_backend": "mock"}, None, lambda *_: None)

    assert "quality_score" in out.segments[0].meta
    assert "quality_score_incomplete" not in out.segments[0].meta
    s1 = out.segments[1]
    assert s1.meta["quality_score"] == {
        "fidelity": 0.0, "fluency": 0.0, "term_consistency": 0.0, "overall": 0.0,
    }
    assert s1.meta["quality_score_incomplete"] is True
    assert s1.meta["quality_issues"] == ["quality judge returned incomplete scores"]
    assert s1.text == "性能惊人"  # text still never altered


@patch("restudio.providers.t2t.quality_judge.get_llm_adapter")
def test_judge_clamps_out_of_range_scores(mock_get_adapter):
    mock_get_adapter.return_value = MockLLMAdapter(responses=[json.dumps([
        {"id": "s0", "fidelity": 9, "fluency": -2, "term_consistency": 5, "issues": []},
        {"id": "s1", "fidelity": "n/a", "fluency": None, "term_consistency": 3, "issues": []},
    ])])

    out = QualityJudgeT2T().process(_transcript(), None, {"llm_backend": "mock"}, None, lambda *_: None)

    s0 = out.segments[0].meta["quality_score"]
    assert s0["fidelity"] == 5.0
    assert s0["fluency"] == 0.0
    # Partial/malformed scores fail closed too: sentinel + incomplete marker.
    s1 = out.segments[1]
    assert s1.meta["quality_score"]["overall"] == 0.0
    assert s1.meta["quality_score_incomplete"] is True


@patch("restudio.providers.t2t.quality_judge.get_llm_adapter")
def test_judge_injects_relevant_glossary(mock_get_adapter):
    adapter = MagicMock()
    adapter.chat.return_value = "[]"
    mock_get_adapter.return_value = adapter

    QualityJudgeT2T().process(
        _transcript(), None, {"llm_backend": "mock"},
        {"GPU": "显卡", "unrelated": "无关"}, lambda *_: None,
    )

    system = adapter.chat.call_args.kwargs["system"]
    assert "GPU -> 显卡" in system
    assert "unrelated" not in system  # filtered out: term not present in chunk


def test_judge_registered_in_registry():
    from restudio.providers import registry

    assert "quality_judge" in registry.list_providers()["t2t"]
    provider = registry.get_t2t("quality_judge")
    assert isinstance(provider, QualityJudgeT2T)
