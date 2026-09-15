"""Tests for the multi-target-language fixes.

Covers: glossary target_lang dimension (+ legacy migration), ffprobe-based
duration probing, per-script ASS fonts, EdgeTTS voice selection, and the
target-language passthrough into TTS / LLM translation for fork variants.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from restudio.contracts.pipeline import (
    InputSpec,
    PipelineConfig,
    T2TNodeConfig,
    T2XOutputConfig,
    X2TConfig,
)
from restudio.contracts.segment import Segment, SourceKind, Transcript
from restudio.glossary.store import GlossaryStore
from restudio.media.ffmpeg_ops import probe_duration_ms
from restudio.media.tts import edge_voice_for
from restudio.providers.t2x._ass import build_ass_file, default_font_for


# --- Glossary: target_lang dimension -------------------------------------------


def test_get_terms_neutral_only_without_language(stores):
    _, glossaries = stores
    glossaries.upsert_term("g", "Apple Silicon", "Apple 芯片")
    glossaries.upsert_term("g", "API", "API (my)", target_lang="my")
    assert glossaries.get_terms("g") == {"Apple Silicon": "Apple 芯片"}


def test_get_terms_specific_overrides_neutral(stores):
    _, glossaries = stores
    glossaries.upsert_term("g", "Apple Silicon", "NEUTRAL")
    glossaries.upsert_term("g", "Apple Silicon", "MY", target_lang="my")
    glossaries.upsert_term("g", "API", "API-neutral")
    terms = glossaries.get_terms("g", "my")
    assert terms == {"Apple Silicon": "MY", "API": "API-neutral"}


def test_get_terms_other_language_keeps_neutral(stores):
    _, glossaries = stores
    glossaries.upsert_term("g", "Apple Silicon", "NEUTRAL")
    glossaries.upsert_term("g", "Apple Silicon", "MY", target_lang="my")
    assert glossaries.get_terms("g", "th") == {"Apple Silicon": "NEUTRAL"}


def test_delete_term_scoped_to_language(stores):
    _, glossaries = stores
    glossaries.upsert_term("g", "X", "neutral")
    glossaries.upsert_term("g", "X", "my-variant", target_lang="my")
    glossaries.delete_term("g", "X", target_lang="my")
    assert glossaries.get_terms("g", "my") == {"X": "neutral"}


def test_list_terms_includes_target_lang(stores):
    _, glossaries = stores
    glossaries.upsert_term("g", "X", "n")
    glossaries.upsert_term("g", "X", "t", target_lang="th")
    langs = {row["target_lang"] for row in glossaries.list_terms("g")}
    assert langs == {"", "th"}


def test_old_glossary_terms_table_migrates(tmp_path):
    """Pre-target_lang databases keep their terms (as language-neutral '')."""
    db = tmp_path / "legacy.db"
    legacy = sqlite3.connect(db)
    legacy.execute(
        """
        CREATE TABLE glossary_terms (
            glossary_id TEXT NOT NULL,
            source      TEXT NOT NULL,
            target      TEXT NOT NULL,
            updated_at  TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (glossary_id, source)
        )
        """
    )
    legacy.execute(
        "INSERT INTO glossary_terms (glossary_id, source, target) VALUES ('g', 'X', 'legacy')"
    )
    legacy.commit()
    legacy.close()

    from restudio.projects.db import connect

    conn = connect(db)
    store = GlossaryStore(conn=conn)
    assert store.get_terms("g") == {"X": "legacy"}
    # New language-specific rows can coexist with the migrated neutral row.
    store.upsert_term("g", "X", "th-word", target_lang="th")
    assert store.get_terms("g", "th") == {"X": "th-word"}


# --- ffprobe-based duration -----------------------------------------------------


@patch("restudio.media.ffmpeg_ops.subprocess.run")
@patch("restudio.media.ffmpeg_ops.shutil.which", return_value="/fake/ffprobe")
def test_probe_duration_ms_calls_ffprobe(_which, mock_run):
    mock_run.return_value = MagicMock(stdout="12.5\n")
    assert probe_duration_ms("/fake/x.mp4") == 12500
    argv = mock_run.call_args.args[0]
    assert argv[0] == "/fake/ffprobe"
    assert "format=duration" in argv


# --- ASS fonts per script --------------------------------------------------------


def test_default_font_for_scripts():
    assert default_font_for("my") == "Myanmar Text"
    assert default_font_for("th-TH") == "Leelawadee UI"
    assert default_font_for("km") == "Khmer UI"
    assert default_font_for("zh-CN") == "Arial"
    assert default_font_for(None) == "Arial"


def test_build_ass_file_uses_script_font(tmp_path):
    t = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[Segment(id="s0", text="x", start_ms=0, end_ms=10)],
    )
    path = build_ass_file(t, str(tmp_path), variant="my")
    assert "Myanmar Text" in Path(path).read_text(encoding="utf-8")


def test_build_ass_file_font_override(tmp_path):
    t = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[Segment(id="s0", text="x", start_ms=0, end_ms=10)],
    )
    path = build_ass_file(t, str(tmp_path), variant="my", font="Padauk")
    content = Path(path).read_text(encoding="utf-8")
    assert "Padauk" in content
    assert "Myanmar Text" not in content


# --- EdgeTTS voice by language ----------------------------------------------------


def test_edge_voice_for_language():
    assert edge_voice_for("my") == "my-MM-NilarNeural"
    assert edge_voice_for("th-TH") == "th-TH-PremwadeeNeural"
    assert edge_voice_for(None) == "zh-CN-XiaoxiaoNeural"


def test_edge_tts_adapter_uses_language_voice():
    from restudio.media.tts import EdgeTTSAdapter

    adapter = EdgeTTSAdapter()  # no fixed voice -> pick by language
    assert adapter.voice is None


# --- TTS gets the target language of the variant -----------------------------------


@patch("restudio.providers.t2x.dubbed_video.DubbedVideoT2X._audio_duration_ms")
@patch("restudio.providers.t2x.dubbed_video._run")
@patch("restudio.providers.t2x.dubbed_video.mix")
@patch("restudio.providers.t2x.dubbed_video.compose")
@patch("restudio.providers.t2x.dubbed_video.DubbedVideoT2X._resolve_tts_adapter")
@patch("restudio.providers.t2x.dubbed_video.get_time_stretch_adapter")
def test_dubbed_video_passes_target_language_to_tts(
    mock_aligner_factory,
    mock_tts_factory,
    mock_compose,
    mock_mix,
    mock_run,
    mock_duration,
    tmp_path: Path,
):
    mock_duration.return_value = 500
    source_media = str(tmp_path / "source.mp4")
    Path(source_media).write_bytes(b"fake")

    fake_tts = MagicMock()

    def side_effect(text, out_wav, **kwargs):
        Path(out_wav).write_bytes(b"RIFF\x00\x00\x00\x00WAVE")

    fake_tts.synthesize.side_effect = side_effect
    mock_tts_factory.return_value = fake_tts

    fake_aligner = MagicMock()
    fake_aligner.fit = MagicMock(return_value=("aligned.wav", True))
    mock_aligner_factory.return_value = fake_aligner

    # The accompaniment must EXIST: A4 made missing-BGM an explicit, user-facing
    # policy (default: vocal-only), so this test pins the happy path.
    accompaniment = tmp_path / "accompaniment.wav"
    accompaniment.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")

    transcript = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[Segment(id="s0", text="hello", start_ms=0, end_ms=1200)],
        meta={"accompaniment_path": str(accompaniment)},
    )

    from restudio.providers.t2x.dubbed_video import DubbedVideoT2X

    DubbedVideoT2X().generate(
        transcript,
        source_media,
        prompt=None,
        params={"target_lang": "th", "voice_clone": False, "burn_ass": False, "tts_backend": "remote"},
        workdir=str(tmp_path / "work"),
        on_progress=lambda *_: None,
    )

    assert fake_tts.synthesize.call_count == 1
    assert fake_tts.synthesize.call_args.kwargs["language"] == "th"
    # Engine selection flows through to the adapter factory too.
    assert mock_tts_factory.call_args.args[1] == "qwen3-tts"


# --- LLM T2T derives target language from the variant ------------------------------


@patch("restudio.providers.t2t.llm.get_llm_adapter")
def test_llm_t2t_variant_sets_target_language(mock_get_adapter):
    adapter = MagicMock()
    adapter.chat.return_value = '[{"id": "s0", "text": "ok"}]'
    mock_get_adapter.return_value = adapter

    t = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[Segment(id="s0", text="hello")],
        meta={"_variant": "th"},
    )
    from restudio.providers.t2t.llm import LLMT2T

    LLMT2T().process(t, None, {"llm_backend": "mock"}, None, lambda *_: None)
    system = adapter.chat.call_args.kwargs["system"]
    assert "Target language: th" in system


@patch("restudio.providers.t2t.llm.get_llm_adapter")
def test_llm_t2t_explicit_target_lang_wins_over_variant(mock_get_adapter):
    adapter = MagicMock()
    adapter.chat.return_value = '[{"id": "s0", "text": "ok"}]'
    mock_get_adapter.return_value = adapter

    t = Transcript(
        source_kind=SourceKind.VIDEO,
        segments=[Segment(id="s0", text="hello")],
        meta={"_variant": "th"},
    )
    from restudio.providers.t2t.llm import LLMT2T

    LLMT2T().process(t, None, {"llm_backend": "mock", "target_lang": "my"}, None, lambda *_: None)
    system = adapter.chat.call_args.kwargs["system"]
    assert "Target language: my" in system


# --- Orchestrator injects per-variant glossary terms -------------------------------


@pytest.mark.asyncio
async def test_fork_pipeline_uses_per_language_glossary(orch, stores, collector):
    projects, glossaries = stores
    projects.create("glossary_fork", "demo")
    glossaries.upsert_term("g1", "Apple Silicon", "NEUTRAL_TERM")
    glossaries.upsert_term("g1", "Apple Silicon", "MY_TERM", target_lang="my")
    glossaries.upsert_term("g1", "Apple Silicon", "TH_TERM", target_lang="th")

    cfg = PipelineConfig(
        project_id="glossary_fork",
        input=InputSpec(type=SourceKind.VIDEO, path="/fake/video.mp4"),
        glossary_id="g1",
        x2t=X2TConfig(provider="mock", params={"diarization": False}),
        pause_after_x2t=False,
        t2t=[
            T2TNodeConfig(id="fork", provider="control", fork_to=["my", "th"]),
            T2TNodeConfig(id="translate", provider="mock", params={}),
        ],
        t2x=[
            T2XOutputConfig(format="bilingual_srt_my", provider="subtitle", variant="my"),
            T2XOutputConfig(format="bilingual_srt_th", provider="subtitle", variant="th"),
        ],
    )

    await orch.run(cfg, collector)

    arts = projects.list_artifacts("glossary_fork")
    my_text = open(arts["bilingual_srt_my"], encoding="utf-8").read()
    th_text = open(arts["bilingual_srt_th"], encoding="utf-8").read()
    # Each language got its own term, overriding the neutral one.
    assert "MY_TERM" in my_text
    assert "NEUTRAL_TERM" not in my_text
    assert "TH_TERM" in th_text
    assert "NEUTRAL_TERM" not in th_text
