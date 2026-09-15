"""SQLite connection + schema with lightweight migrations.

One small file-backed db; sufficient for MVP.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    config_json TEXT,           -- last PipelineConfig
    status      TEXT DEFAULT 'created',
    created_at  TEXT DEFAULT (datetime('now'))
);

-- Per-stage saved output (the intermediate results that enable resume / single-stage
-- rerun / pause). We store a pointer to a json file on disk, not the blob, to keep
-- the db light. NOTE: we store CURRENT state only — NOT full version history (V1).
CREATE TABLE IF NOT EXISTS stage_results (
    project_id  TEXT NOT NULL,
    stage       TEXT NOT NULL,   -- 'x2t' | 't2t'
    path        TEXT NOT NULL,
    updated_at  TEXT DEFAULT (datetime('now')),
    PRIMARY KEY (project_id, stage)
);

CREATE TABLE IF NOT EXISTS artifacts (
    project_id  TEXT NOT NULL,
    format      TEXT NOT NULL,   -- 'dubbed_video' | 'bilingual_srt' | 'blog_markdown' ...
    path        TEXT NOT NULL,
    created_at  TEXT DEFAULT (datetime('now')),
    PRIMARY KEY (project_id, format)
);

CREATE TABLE IF NOT EXISTS glossaries (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    description TEXT DEFAULT '',
    source_lang TEXT DEFAULT '',
    target_lang TEXT DEFAULT '',
    created_at  TEXT DEFAULT (datetime('now')),
    updated_at  TEXT DEFAULT (datetime('now'))
);

-- The glossary is QUALITY infrastructure: terms injected into translation and
-- written back from proofreading. Exact-match map for MVP. Terms carry a
-- target_lang dimension so ONE glossary can serve many target languages in a
-- fork/merge pipeline ('' = language-neutral, applies to every target).
CREATE TABLE IF NOT EXISTS glossary_terms (
    glossary_id TEXT NOT NULL,
    source      TEXT NOT NULL,
    target_lang TEXT NOT NULL DEFAULT '',
    target      TEXT NOT NULL,
    updated_at  TEXT DEFAULT (datetime('now')),
    PRIMARY KEY (glossary_id, source, target_lang)
);

CREATE TABLE IF NOT EXISTS pipeline_templates (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    description TEXT DEFAULT '',
    config_json TEXT NOT NULL,   -- PipelineTemplate serialised as JSON
    created_at  TEXT DEFAULT (datetime('now')),
    updated_at  TEXT DEFAULT (datetime('now'))
);

-- Voice assets (D2): reusable reference recordings for voice-cloning TTS.
-- Applied automatically by T2X outputs via params["voice_id"] — part of the
-- asset-accumulation moat alongside the glossary.
CREATE TABLE IF NOT EXISTS voices (
    id             TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    description    TEXT DEFAULT '',
    language       TEXT DEFAULT '',
    ref_audio_path TEXT NOT NULL,
    ref_text       TEXT DEFAULT '',   -- transcript of the reference audio
    created_at     TEXT DEFAULT (datetime('now')),
    updated_at     TEXT DEFAULT (datetime('now'))
);
"""


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return {r["name"] for r in rows}


def _ensure_columns(conn: sqlite3.Connection) -> None:
    """Lightweight migration: add columns/tables that existed before this version."""
    conn.executescript(SCHEMA)

    glossaries_cols = _columns(conn, "glossaries")
    if "description" not in glossaries_cols:
        conn.execute("ALTER TABLE glossaries ADD COLUMN description TEXT DEFAULT ''")
    if "source_lang" not in glossaries_cols:
        conn.execute("ALTER TABLE glossaries ADD COLUMN source_lang TEXT DEFAULT ''")
    if "target_lang" not in glossaries_cols:
        conn.execute("ALTER TABLE glossaries ADD COLUMN target_lang TEXT DEFAULT ''")
    if "updated_at" not in glossaries_cols:
        conn.execute("ALTER TABLE glossaries ADD COLUMN updated_at TEXT DEFAULT ''")

    # glossary_terms predating the target_lang dimension must be rebuilt: the old
    # PRIMARY KEY (glossary_id, source) cannot be altered in place.
    terms_cols = _columns(conn, "glossary_terms")
    if terms_cols and "target_lang" not in terms_cols:
        conn.executescript(
            """
            CREATE TABLE glossary_terms_new (
                glossary_id TEXT NOT NULL,
                source      TEXT NOT NULL,
                target_lang TEXT NOT NULL DEFAULT '',
                target      TEXT NOT NULL,
                updated_at  TEXT DEFAULT (datetime('now')),
                PRIMARY KEY (glossary_id, source, target_lang)
            );
            INSERT INTO glossary_terms_new (glossary_id, source, target_lang, target, updated_at)
                SELECT glossary_id, source, '', target, COALESCE(updated_at, datetime('now'))
                FROM glossary_terms;
            DROP TABLE glossary_terms;
            ALTER TABLE glossary_terms_new RENAME TO glossary_terms;
            """
        )


def connect(db_path: Path) -> sqlite3.Connection:
    """Connect to the SQLite db, creating schema and migrating as needed."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    _ensure_columns(conn)
    conn.commit()
    return conn


connect.__doc__ = "Connect to the SQLite db, creating schema and migrating as needed."
