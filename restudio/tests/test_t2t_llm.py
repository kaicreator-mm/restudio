"""Tests for LLM T2T chunking and source_text stashing."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from restudio.contracts.segment import Segment, Transcript
from restudio.media.llm import MockLLMAdapter, OpenAIAdapter
from restudio.providers.t2t.llm import (
    LLMT2T,
    _chunk_segments,
    _filter_glossary_for_chunk,
    _flag_length_overflow,
)


def test_chunk_segments_respects_token_budget():
    segments = [Segment(id=f"s{i}", text="word " * 100) for i in range(10)]
    chunks = _chunk_segments(segments, max_tokens=50, overlap=1)
    assert len(chunks) > 1
    # Each chunk after the first should start with the last segment of the previous chunk.
    for i, chunk in enumerate(chunks[1:], start=1):
        prev_last = chunks[i - 1][-1]
        assert chunk[0].id == prev_last.id
        # The overlap segment must also appear only once in the new chunk's non-overlap portion
        # (i.e., the chunk has more than just the overlap).
        assert len(chunk) > 1 or i == len(chunks) - 1


def test_chunk_segments_no_overlap():
    segments = [Segment(id=f"s{i}", text="x") for i in range(5)]
    chunks = _chunk_segments(segments, max_tokens=1000, overlap=0)
    assert len(chunks) == 1


@patch("restudio.providers.t2t.llm.get_llm_adapter")
def test_llm_process_stashes_source_text(mock_get_adapter):
    mock_get_adapter.return_value = MockLLMAdapter(
        responses=['[{"id": "s0", "text": "translated"}]']
    )

    t = Transcript(source_kind="video", segments=[Segment(id="s0", text="hello")])
    out = LLMT2T().process(t, None, {"llm_backend": "mock"}, None, lambda *_: None)
    assert out.segments[0].text == "translated"
    assert out.segments[0].meta["source_text"] == "hello"


@patch("restudio.providers.t2t.llm.get_llm_adapter")
def test_llm_process_emits_emotion(mock_get_adapter):
    mock_get_adapter.return_value = MockLLMAdapter(
        responses=['[{"id": "s0", "text": "translated", "emotion": "excited"}]']
    )

    t = Transcript(source_kind="video", segments=[Segment(id="s0", text="hello")])
    out = LLMT2T().process(t, None, {"llm_backend": "mock", "emit_emotion": True}, None, lambda *_: None)
    assert out.segments[0].meta["emotion"] == "excited"


@patch("restudio.providers.t2t.llm.get_llm_adapter")
def test_llm_chunking_calls_api_multiple_times(mock_get_adapter):
    mock_get_adapter.return_value = MockLLMAdapter(
        responses=[
            '[{"id": "s0", "text": "a"}]',
            '[{"id": "s1", "text": "b"}]',
        ]
    )

    segments = [Segment(id="s0", text="word " * 1000), Segment(id="s1", text="word " * 1000)]
    t = Transcript(source_kind="video", segments=segments)
    out = LLMT2T().process(
        t, None, {"llm_backend": "mock", "max_tokens_per_chunk": 50, "chunk_overlap": 0}, None, lambda *_: None
    )

    assert out.segments[0].text == "a"
    assert out.segments[1].text == "b"


def test_estimate_tokens_prefers_tiktoken():
    from restudio.providers.t2t.llm import _estimate_tokens

    with patch("restudio.providers.t2t.llm.tiktoken") as mock_tiktoken:
        enc = MagicMock()
        enc.encode.return_value = [0] * 5
        mock_tiktoken.encoding_for_model.return_value = enc
        assert _estimate_tokens("hello", model="gpt-4") == 5
        mock_tiktoken.encoding_for_model.assert_called_once_with("gpt-4")


def test_estimate_tokens_fallback_on_tiktoken_error():
    from restudio.providers.t2t.llm import _estimate_tokens

    with patch("restudio.providers.t2t.llm.tiktoken") as mock_tiktoken:
        mock_tiktoken.encoding_for_model.side_effect = KeyError("model")
        # B2: script-aware fallback — latin-ish text averages ~4 chars/token.
        assert _estimate_tokens("hello world", model="unknown") == len("hello world") // 4


def test_estimate_tokens_fallback_is_cjk_aware():
    """B2: CJK characters count ~1 token each (len//3 badly under-counted them)."""
    from restudio.providers.t2t.llm import _estimate_tokens

    with patch("restudio.providers.t2t.llm.tiktoken", None):
        cjk = _estimate_tokens("你好，世界")
        latin = _estimate_tokens("hello world")
        assert cjk == 5  # every char (incl. fullwidth comma) is ~1 token
        assert latin == len("hello world") // 4
        assert cjk > latin  # same-ish length, very different token counts


@patch("restudio.providers.t2t.llm.tiktoken", None)
@patch("restudio.providers.t2t.llm.get_llm_adapter")
def test_llm_output_budget_shrinks_input_chunks(mock_get_adapter):
    """B2: max_output_tokens reserves response headroom from the chunk budget."""
    adapter = MagicMock()
    adapter.chat.return_value = "[]"  # no items -> segments stay untouched
    mock_get_adapter.return_value = adapter

    # ~125 tokens each under the char heuristic ("word " * 100 = 500 chars).
    segments = [Segment(id=f"s{i}", text="word " * 100) for i in range(6)]
    t = Transcript(source_kind="video", segments=segments)

    # Whole budget available for input -> one chunk.
    LLMT2T().process(
        t, None,
        {"llm_backend": "mock", "max_tokens_per_chunk": 2000, "max_output_tokens": 0, "chunk_overlap": 0},
        None, lambda *_: None,
    )
    assert adapter.chat.call_count == 1

    adapter.chat.reset_mock()
    # Reserve 1500 output tokens -> input budget 500 -> two chunks.
    LLMT2T().process(
        t, None,
        {"llm_backend": "mock", "max_tokens_per_chunk": 2000, "max_output_tokens": 1500, "chunk_overlap": 0},
        None, lambda *_: None,
    )
    assert adapter.chat.call_count == 2


@patch("restudio.media.llm.time.sleep")
def test_openai_adapter_retries_then_succeeds(_mock_sleep):
    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = [
        RuntimeError("transient"),
        RuntimeError("transient"),
        MagicMock(choices=[MagicMock(message=MagicMock(content="ok"))]),
    ]

    adapter = OpenAIAdapter()
    with patch.object(adapter, "_client", return_value=mock_client):
        result = adapter.chat(None, "hello", "gpt-4", 0.0)
    assert result == "ok"
    assert mock_client.chat.completions.create.call_count == 3


@patch("restudio.media.llm.time.sleep")
def test_openai_adapter_retries_exhausted(_mock_sleep):
    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = RuntimeError("persistent")

    adapter = OpenAIAdapter()
    with patch.object(adapter, "_client", return_value=mock_client):
        with pytest.raises(RuntimeError, match="persistent"):
            adapter.chat(None, "hello", "gpt-4", 0.0)
    assert mock_client.chat.completions.create.call_count == 3


# ---- C1: per-chunk glossary filtering -----------------------------------------

def test_filter_glossary_for_chunk_keeps_only_matching_terms():
    terms = {"API": "接口", "GPU": "显卡", "unrelated": "无关"}
    relevant, omitted = _filter_glossary_for_chunk(terms, "The new API is fast.", cap=100)
    assert relevant == {"API": "接口"}
    assert omitted == 0


def test_filter_glossary_for_chunk_is_case_insensitive():
    terms = {"API": "接口"}
    relevant, _ = _filter_glossary_for_chunk(terms, "the api is fast", cap=100)
    assert relevant == {"API": "接口"}


def test_filter_glossary_for_chunk_caps_and_reports_omitted():
    terms = {f"term{i}": f"译{i}" for i in range(10)}
    text = " ".join(terms.keys())
    relevant, omitted = _filter_glossary_for_chunk(terms, text, cap=4)
    assert len(relevant) == 4
    assert omitted == 6


@patch("restudio.providers.t2t.llm.tiktoken", None)
@patch("restudio.providers.t2t.llm.get_llm_adapter")
def test_glossary_injected_per_chunk_only_when_relevant(mock_get_adapter):
    """C1: a term that only appears in chunk 1 must not bloat chunk 2's prompt."""
    adapter = MagicMock()
    adapter.chat.side_effect = [
        '[{"id": "s0", "text": "a"}]',
        '[{"id": "s1", "text": "b"}]',
    ]
    mock_get_adapter.return_value = adapter

    segments = [
        Segment(id="s0", text="word " * 300 + " the API is here"),
        Segment(id="s1", text="word " * 300 + " no glossary terms here"),
    ]
    t = Transcript(source_kind="video", segments=segments)
    LLMT2T().process(
        t, None,
        {"llm_backend": "mock", "max_tokens_per_chunk": 600, "max_output_tokens": 100, "chunk_overlap": 0},
        {"API": "接口"}, lambda *_: None,
    )

    assert adapter.chat.call_count == 2
    system_1 = adapter.chat.call_args_list[0].kwargs["system"]
    system_2 = adapter.chat.call_args_list[1].kwargs["system"]
    assert "MANDATORY glossary" in system_1
    assert "API -> 接口" in system_1
    assert "MANDATORY glossary" not in system_2


# ---- D5: refine (second polishing pass) ---------------------------------------

@patch("restudio.providers.t2t.llm.get_llm_adapter")
def test_refine_polishes_draft_in_second_pass(mock_get_adapter):
    adapter = MagicMock()
    adapter.chat.side_effect = [
        '[{"id": "s0", "text": "draft translation"}]',
        '[{"id": "s0", "text": "polished translation"}]',
    ]
    mock_get_adapter.return_value = adapter

    t = Transcript(source_kind="video", segments=[Segment(id="s0", text="hello")])
    out = LLMT2T().process(
        t, None, {"llm_backend": "mock", "refine": True}, None, lambda *_: None
    )

    assert adapter.chat.call_count == 2
    assert out.segments[0].text == "polished translation"
    assert out.segments[0].meta["source_text"] == "hello"
    # The refine call carries source + draft so meaning can be checked.
    refine_user = adapter.chat.call_args_list[1].kwargs["user"]
    assert '"source": "hello"' in refine_user
    assert "draft translation" in refine_user
    refine_system = adapter.chat.call_args_list[1].kwargs["system"]
    assert "meaning" in refine_system.lower()


@patch("restudio.providers.t2t.llm.get_llm_adapter")
def test_refine_off_by_default(mock_get_adapter):
    adapter = MagicMock()
    adapter.chat.return_value = '[{"id": "s0", "text": "only pass"}]'
    mock_get_adapter.return_value = adapter

    t = Transcript(source_kind="video", segments=[Segment(id="s0", text="hello")])
    LLMT2T().process(t, None, {"llm_backend": "mock"}, None, lambda *_: None)
    assert adapter.chat.call_count == 1


@patch("restudio.providers.t2t.llm.get_llm_adapter")
def test_refine_keeps_draft_when_refined_item_missing(mock_get_adapter):
    adapter = MagicMock()
    adapter.chat.side_effect = [
        '[{"id": "s0", "text": "draft"}, {"id": "s1", "text": "draft2"}]',
        '[{"id": "s0", "text": "polished"}]',  # s1 dropped by the editor
    ]
    mock_get_adapter.return_value = adapter

    t = Transcript(
        source_kind="video",
        segments=[Segment(id="s0", text="a"), Segment(id="s1", text="b")],
    )
    out = LLMT2T().process(
        t, None, {"llm_backend": "mock", "refine": True}, None, lambda *_: None
    )
    assert out.segments[0].text == "polished"
    assert out.segments[1].text == "draft2"  # never lose a translation


@patch("restudio.providers.t2t.llm.get_llm_adapter")
def test_refine_keeps_glossary_terms(mock_get_adapter):
    adapter = MagicMock()
    adapter.chat.side_effect = [
        '[{"id": "s0", "text": "the GPU draft"}]',
        '[{"id": "s0", "text": "the GPU polished"}]',
    ]
    mock_get_adapter.return_value = adapter

    t = Transcript(source_kind="video", segments=[Segment(id="s0", text="the GPU")])
    LLMT2T().process(
        t, None, {"llm_backend": "mock", "refine": True}, {"GPU": "显卡"}, lambda *_: None
    )
    refine_system = adapter.chat.call_args_list[1].kwargs["system"]
    assert "GPU -> 显卡" in refine_system


# ---- D6: post-translation length validation ----------------------------------

def test_flag_length_overflow_cjk_heuristic():
    # zh: 4.5 chars/s. 10 chars -> ~2222ms > 1000ms slot -> flagged.
    seg = Segment(id="s0", text="这是一个很长的中文句子", start_ms=0, end_ms=1000)
    assert _flag_length_overflow([seg], "zh-CN") == 1
    assert seg.meta["length_overflow"]["slot_ms"] == 1000
    assert seg.meta["length_overflow"]["est_ms"] == int(11 / 4.5 * 1000)


def test_flag_length_overflow_latin_heuristic():
    # Latin: 15 chars/s. 30 chars -> 2000ms > 1000ms slot -> flagged.
    seg = Segment(id="s0", text="x" * 30, start_ms=0, end_ms=1000)
    assert _flag_length_overflow([seg], "en") == 1
    # 15 chars in the same slot fits fine.
    ok = Segment(id="s1", text="x" * 15, start_ms=0, end_ms=1000)
    assert _flag_length_overflow([ok], "en") == 0
    assert "length_overflow" not in ok.meta


def test_flag_length_overflow_untimed_and_no_lang():
    untimed = Segment(id="s0", text="x" * 100)
    assert _flag_length_overflow([untimed], None) == 0
    # Unknown language falls back to the latin heuristic.
    seg = Segment(id="s0", text="x" * 30, start_ms=0, end_ms=1000)
    assert _flag_length_overflow([seg], None) == 1


def test_flag_length_overflow_uses_variant_text():
    seg = Segment(
        id="s0", text="short", start_ms=0, end_ms=1000,
        # 20 chars at the latin fallback (15 chars/s) -> ~1333ms > 1000ms slot.
        meta={"text_my": "မ" * 20},
    )
    assert _flag_length_overflow([seg], "my", variant="my") == 1


@patch("restudio.providers.t2t.llm.get_llm_adapter")
def test_process_flags_overflow_for_timed_transcripts(mock_get_adapter):
    # 16-char zh translation into a 1000ms slot -> est ~3555ms -> flagged + warned.
    mock_get_adapter.return_value = MockLLMAdapter(
        responses=['[{"id": "s0", "text": "这是一段非常非常长的中文翻译文本"}]']
    )
    t = Transcript(
        source_kind="video",
        segments=[Segment(id="s0", text="hello", start_ms=0, end_ms=1000)],
    )
    messages: list[str] = []
    out = LLMT2T().process(
        t, None, {"llm_backend": "mock", "target_lang": "zh-CN"}, None,
        lambda msg, frac: messages.append(msg),
    )
    assert "length_overflow" in out.segments[0].meta
    assert any("length_overflow" in m for m in messages)


# ---- D7: cost observability ---------------------------------------------------

@patch("restudio.media.llm.time.sleep")
def test_openai_adapter_accumulates_usage(_mock_sleep):
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = MagicMock(
        choices=[MagicMock(message=MagicMock(content="ok"))],
        usage=MagicMock(prompt_tokens=100, completion_tokens=40, total_tokens=140),
    )
    adapter = OpenAIAdapter()
    with patch.object(adapter, "_client", return_value=mock_client):
        adapter.chat(None, "a", "gpt-4", 0.0)
        adapter.chat(None, "b", "gpt-4", 0.0)
    assert adapter.usage == {
        "calls": 2, "prompt_tokens": 200, "completion_tokens": 80, "total_tokens": 280,
    }


@patch("restudio.media.llm.time.sleep")
def test_openai_adapter_usage_tolerates_missing_usage(_mock_sleep):
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = MagicMock(
        choices=[MagicMock(message=MagicMock(content="ok"))], usage=None,
    )
    adapter = OpenAIAdapter()
    with patch.object(adapter, "_client", return_value=mock_client):
        adapter.chat(None, "a", "gpt-4", 0.0)
    assert adapter.usage == {
        "calls": 1, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0,
    }


@patch("restudio.providers.t2t.llm.get_llm_adapter")
def test_process_records_stats_llm(mock_get_adapter):
    adapter = MagicMock()
    adapter.chat.return_value = '[{"id": "s0", "text": "translated"}]'
    adapter.usage = {"calls": 1, "prompt_tokens": 50, "completion_tokens": 20, "total_tokens": 70}
    mock_get_adapter.return_value = adapter
    t = Transcript(source_kind="video", segments=[Segment(id="s0", text="hello")])
    out = LLMT2T().process(t, None, {"llm_backend": "mock"}, None, lambda *_: None)
    assert out.meta["_stats_llm"] == adapter.usage
    assert out.meta["_stats_llm"] is not adapter.usage  # defensive copy


@patch("restudio.providers.t2t.llm.get_llm_adapter")
def test_process_skips_stats_for_usageless_adapters(mock_get_adapter):
    mock_get_adapter.return_value = MockLLMAdapter(
        responses=['[{"id": "s0", "text": "x"}]']
    )
    t = Transcript(source_kind="video", segments=[Segment(id="s0", text="hello")])
    out = LLMT2T().process(t, None, {"llm_backend": "mock"}, None, lambda *_: None)
    assert "_stats_llm" not in out.meta
