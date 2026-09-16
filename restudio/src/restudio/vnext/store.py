from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from restudio.config import settings
from restudio.contracts.vnext import (
    EvidencePackage,
    ProductionMemory,
    ProductionPlan,
    ProductionRule,
    ReviewCase,
    ReviewStatus,
    RuleProposal,
    TargetDesignSession,
    TargetXSpecification,
)

T = TypeVar("T", bound=BaseModel)


class VNextStore:
    """Local-first structured metadata store for vNext product state.

    The generic JSON-object table is intentional for this early product layer,
    but production call sites use typed helpers so persistence shape does not
    leak into domain logic.
    """

    def __init__(self, path: Path | None = None):
        self.path = path or (settings.data_dir / "vnext.db")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _conn(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def _init(self) -> None:
        with self._conn() as connection:
            connection.executescript(
                """
                create table if not exists vnext_objects (
                    kind text not null,
                    id text not null,
                    project_id text,
                    payload text not null,
                    updated_at text default current_timestamp,
                    primary key(kind, id)
                );
                create index if not exists idx_vnext_project on vnext_objects(kind, project_id);
                """
            )

    def put(self, kind: str, obj_id: str, model: BaseModel, project_id: str | None = None) -> None:
        with self._conn() as connection:
            connection.execute(
                """insert into vnext_objects(kind,id,project_id,payload,updated_at)
                   values(?,?,?,?,current_timestamp)
                   on conflict(kind,id) do update set project_id=excluded.project_id,
                   payload=excluded.payload, updated_at=current_timestamp""",
                (kind, obj_id, project_id, model.model_dump_json()),
            )

    def get(self, kind: str, obj_id: str, cls: type[T]) -> T | None:
        with self._conn() as connection:
            row = connection.execute(
                "select payload from vnext_objects where kind=? and id=?",
                (kind, obj_id),
            ).fetchone()
        return cls.model_validate_json(row["payload"]) if row else None

    def list(self, kind: str, cls: type[T], project_id: str | None = None) -> list[T]:
        sql = "select payload from vnext_objects where kind=?"
        args: list[object] = [kind]
        if project_id is not None:
            sql += " and project_id=?"
            args.append(project_id)
        # SQLite CURRENT_TIMESTAMP has second-level precision. rowid breaks ties
        # deterministically so get_latest_spec/plan cannot return an older object
        # when two selections are persisted within the same second.
        sql += " order by updated_at desc, rowid desc"
        with self._conn() as connection:
            rows = connection.execute(sql, args).fetchall()
        return [cls.model_validate_json(row["payload"]) for row in rows]

    def delete(self, kind: str, obj_id: str) -> None:
        with self._conn() as connection:
            connection.execute("delete from vnext_objects where kind=? and id=?", (kind, obj_id))

    def put_design(self, obj: TargetDesignSession) -> None:
        self.put("target_design", obj.id, obj, obj.project_id)

    def get_design(self, obj_id: str) -> TargetDesignSession | None:
        return self.get("target_design", obj_id, TargetDesignSession)

    def put_spec(self, obj: TargetXSpecification) -> None:
        self.put("target_spec", obj.id, obj, obj.project_id)

    def list_specs(self, project_id: str) -> list[TargetXSpecification]:
        return self.list("target_spec", TargetXSpecification, project_id)

    def get_latest_spec(self, project_id: str) -> TargetXSpecification | None:
        specs = self.list_specs(project_id)
        return specs[0] if specs else None

    def put_plan(self, obj: ProductionPlan) -> None:
        self.put("production_plan", obj.id, obj, obj.project_id)

    def list_plans(self, project_id: str) -> list[ProductionPlan]:
        return self.list("production_plan", ProductionPlan, project_id)

    def get_latest_plan(self, project_id: str) -> ProductionPlan | None:
        plans = self.list_plans(project_id)
        return plans[0] if plans else None

    def put_review(self, obj: ReviewCase) -> None:
        self.put("review_case", obj.id, obj, obj.project_id)

    def list_reviews(self, project_id: str | None = None) -> list[ReviewCase]:
        return self.list("review_case", ReviewCase, project_id)

    def supersede_open_reviews(self, project_id: str, *, superseded_by_spec_id: str) -> list[str]:
        """Close review cases that belong to a production direction being replaced."""
        changed: list[str] = []
        now = datetime.now(timezone.utc).isoformat()
        for review in self.list_reviews(project_id):
            if review.status != ReviewStatus.OPEN:
                continue
            review.status = ReviewStatus.SUPERSEDED
            review.resolution = {
                "reason": "target_reselected",
                "superseded_by_spec_id": superseded_by_spec_id,
            }
            review.resolved_at = now
            self.put_review(review)
            changed.append(review.id)
        return changed

    def put_rule_proposal(self, obj: RuleProposal) -> None:
        self.put("rule_proposal", obj.id, obj, obj.project_id)

    def put_rule(self, obj: ProductionRule) -> None:
        self.put("production_rule", obj.id, obj, obj.project_id)

    def list_rules(self, project_id: str | None = None) -> list[ProductionRule]:
        return self.list("production_rule", ProductionRule, project_id)

    def put_memory(self, obj: ProductionMemory) -> None:
        self.put("production_memory", obj.project_id, obj, obj.project_id)

    def get_memory(self, project_id: str) -> ProductionMemory | None:
        return self.get("production_memory", project_id, ProductionMemory)

    def put_evidence(self, obj: EvidencePackage) -> None:
        self.put("evidence", obj.project_id, obj, obj.project_id)

    def get_evidence(self, project_id: str) -> EvidencePackage | None:
        return self.get("evidence", project_id, EvidencePackage)
