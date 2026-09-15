"""PipelineTemplateStore — reusable pipeline configuration templates.

Templates are stored in SQLite (like glossaries) so the UI can list and pick them
when creating a project. A project copies the template config at creation time
(snapshot semantics).
"""

from __future__ import annotations


import sqlite3
from datetime import datetime

from restudio.config import settings
from restudio.contracts.pipeline_template import PipelineTemplate
from restudio.projects.db import connect


class PipelineTemplateStore:
    def __init__(self, conn: sqlite3.Connection | None = None):
        self.conn = conn or connect(settings.db_path)

    # --- CRUD -----------------------------------------------------------------

    def create(self, template: PipelineTemplate) -> None:
        now = datetime.now().isoformat()
        self.conn.execute(
            """
            INSERT INTO pipeline_templates (id, name, description, config_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                template.id,
                template.name,
                template.description,
                template.model_dump_json(),
                now,
                now,
            ),
        )
        self.conn.commit()

    def list_all(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT id, name, description, created_at, updated_at FROM pipeline_templates ORDER BY updated_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]

    def get(self, template_id: str) -> PipelineTemplate | None:
        row = self.conn.execute(
            "SELECT config_json FROM pipeline_templates WHERE id=?", (template_id,)
        ).fetchone()
        if not row:
            return None
        return PipelineTemplate.model_validate_json(row["config_json"])

    def update(self, template: PipelineTemplate) -> None:
        now = datetime.now().isoformat()
        self.conn.execute(
            """
            UPDATE pipeline_templates
            SET name=?, description=?, config_json=?, updated_at=?
            WHERE id=?
            """,
            (
                template.name,
                template.description,
                template.model_dump_json(),
                now,
                template.id,
            ),
        )
        self.conn.commit()

    def delete(self, template_id: str) -> None:
        self.conn.execute("DELETE FROM pipeline_templates WHERE id=?", (template_id,))
        self.conn.commit()
