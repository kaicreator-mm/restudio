"""GlossaryStore — translation QUALITY infrastructure (F4).

Two modes, both MVP:
  * ACTIVE management: create/list/add/update/delete terms; pre-seed before the
    first video so terminology is right from the start.
  * PASSIVE accumulation: when a user fixes a term at a proofreading point, call
    upsert_term() so it's auto-applied next time.

The translate T2T node reads get_terms() and injects them into its prompt (enforced).

Deferred to V1+ (NOT here): grouping/inheritance, semantic match, team sharing,
bulk import/EXPORT (export should be controlled so the moat isn't a portable CSV),
version history.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from restudio.config import settings
from restudio.contracts.glossary_template import GlossaryTemplate
from restudio.projects.db import connect


class GlossaryStore:
    def __init__(self, conn: sqlite3.Connection | None = None):
        self.conn = conn or connect(settings.db_path)

    # --- Glossary metadata ----------------------------------------------------

    def create(self, template: GlossaryTemplate) -> None:
        now = datetime.now().isoformat()
        self.conn.execute(
            """
            INSERT INTO glossaries (id, name, description, source_lang, target_lang, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                template.id,
                template.name,
                template.description,
                template.source_lang,
                template.target_lang,
                now,
                now,
            ),
        )
        self.conn.commit()

    def list_all(self) -> list[dict]:
        rows = self.conn.execute(
            """
            SELECT id, name, description, source_lang, target_lang, created_at, updated_at
            FROM glossaries
            ORDER BY updated_at DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]

    def get(self, glossary_id: str) -> GlossaryTemplate | None:
        row = self.conn.execute(
            "SELECT id, name, description, source_lang, target_lang, created_at, updated_at "
            "FROM glossaries WHERE id=?",
            (glossary_id,),
        ).fetchone()
        if not row:
            return None
        return GlossaryTemplate.model_validate(dict(row))

    def update_meta(self, template: GlossaryTemplate) -> None:
        now = datetime.now().isoformat()
        self.conn.execute(
            """
            UPDATE glossaries
            SET name=?, description=?, source_lang=?, target_lang=?, updated_at=?
            WHERE id=?
            """,
            (
                template.name,
                template.description,
                template.source_lang,
                template.target_lang,
                now,
                template.id,
            ),
        )
        self.conn.commit()

    def delete(self, glossary_id: str) -> None:
        self.conn.execute("DELETE FROM glossary_terms WHERE glossary_id=?", (glossary_id,))
        self.conn.execute("DELETE FROM glossaries WHERE id=?", (glossary_id,))
        self.conn.commit()

    # --- Terms ----------------------------------------------------------------

    def get_terms(self, glossary_id: str, target_lang: str | None = None) -> dict[str, str]:
        """Terms as a source->target map.

        With ``target_lang`` (e.g. 'my', 'th'), language-specific terms for that
        language override language-neutral ones ('' rows apply to every target).
        Without it, only language-neutral terms are returned.
        """
        rows = self.conn.execute(
            "SELECT source, target, target_lang FROM glossary_terms WHERE glossary_id=?",
            (glossary_id,),
        ).fetchall()
        neutral: dict[str, str] = {}
        specific: dict[str, str] = {}
        for r in rows:
            row_lang = r["target_lang"] or ""
            if row_lang == "":
                neutral[r["source"]] = r["target"]
            elif target_lang and row_lang == target_lang:
                specific[r["source"]] = r["target"]
        if not target_lang:
            return neutral
        return {**neutral, **specific}

    def list_terms(self, glossary_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT source, target, target_lang, updated_at FROM glossary_terms "
            "WHERE glossary_id=? ORDER BY source, target_lang",
            (glossary_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def upsert_term(self, glossary_id: str, source: str, target: str, target_lang: str = "") -> None:
        """Add or correct a term. Used by both manual edits and proofreading writeback.

        ``target_lang=''`` stores a language-neutral term applied to every target.
        """
        self.conn.execute(
            "INSERT OR REPLACE INTO glossary_terms (glossary_id, source, target_lang, target) "
            "VALUES (?, ?, ?, ?)",
            (glossary_id, source.strip(), target_lang.strip(), target.strip()),
        )
        self.conn.commit()

    def delete_term(self, glossary_id: str, source: str, target_lang: str = "") -> None:
        self.conn.execute(
            "DELETE FROM glossary_terms WHERE glossary_id=? AND source=? AND target_lang=?",
            (glossary_id, source, target_lang),
        )
        self.conn.commit()
