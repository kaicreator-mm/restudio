"""Voice asset store (D2) — reusable voice-cloning references.

Same shape as GlossaryStore: a SQLite-backed CRUD registry. Voice assets are
APPLIED automatically by T2X outputs (params["voice_id"] -> the orchestrator
injects the reference audio/text), which is what makes them a workflow asset
rather than a file picker.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from restudio.config import settings
from restudio.contracts.voice_asset import VoiceAsset
from restudio.projects.db import connect


class VoiceAssetStore:
    def __init__(self, conn: sqlite3.Connection | None = None):
        self.conn = conn or connect(settings.db_path)

    def create(self, voice: VoiceAsset) -> None:
        now = datetime.now().isoformat()
        self.conn.execute(
            """
            INSERT INTO voices (id, name, description, language, ref_audio_path, ref_text, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                voice.id,
                voice.name,
                voice.description,
                voice.language,
                voice.ref_audio_path,
                voice.ref_text,
                now,
                now,
            ),
        )
        self.conn.commit()

    def list_all(self) -> list[dict]:
        rows = self.conn.execute(
            """
            SELECT id, name, description, language, ref_audio_path, ref_text, created_at, updated_at
            FROM voices
            ORDER BY updated_at DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]

    def get(self, voice_id: str) -> VoiceAsset | None:
        row = self.conn.execute(
            "SELECT id, name, description, language, ref_audio_path, ref_text, created_at, updated_at "
            "FROM voices WHERE id=?",
            (voice_id,),
        ).fetchone()
        if not row:
            return None
        return VoiceAsset.model_validate(dict(row))

    def update(self, voice: VoiceAsset) -> None:
        now = datetime.now().isoformat()
        self.conn.execute(
            """
            UPDATE voices
            SET name=?, description=?, language=?, ref_audio_path=?, ref_text=?, updated_at=?
            WHERE id=?
            """,
            (
                voice.name,
                voice.description,
                voice.language,
                voice.ref_audio_path,
                voice.ref_text,
                now,
                voice.id,
            ),
        )
        self.conn.commit()

    def delete(self, voice_id: str) -> None:
        self.conn.execute("DELETE FROM voices WHERE id=?", (voice_id,))
        self.conn.commit()
