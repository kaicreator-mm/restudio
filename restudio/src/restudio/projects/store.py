"""ProjectStore — persistence that makes the pipeline resumable and re-runnable.

Stores: project row (+ last config), per-stage intermediate output (as json files),
and final artifacts. Stores CURRENT state only, NOT version history (F6 / non-goals).

A stage may now hold multiple Transcript **variants** (e.g. one per target language
after a T2T fork). Variants are stored in a single container JSON file so resume
and single-stage rerun keep working transparently.

Implementation note: project metadata, stage results and artifact index are stored as
plain JSON files under ``{root}/{project_id}/``. SQLite is intentionally NOT used here;
the glossary continues to use SQLite (see ``glossary/store.py``).
"""

from __future__ import annotations

import json
import sqlite3
import re
from datetime import datetime
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from restudio.config import settings
from restudio.contracts.pipeline import PipelineConfig
from restudio.contracts.segment import Transcript

T = TypeVar("T", bound=BaseModel)
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def validate_safe_id(value: str, *, label: str = "id") -> str:
    if not SAFE_ID_RE.fullmatch(value):
        raise ValueError(f"Invalid {label}: {value!r}")
    return value


def _atomic_write_json(path: Path, data: dict) -> None:
    """Atomic JSON write: write to a temp file then rename into place."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    tmp.replace(path)


def _model_to_json(model: BaseModel) -> dict:
    """Dump a Pydantic model to a plain dict that round-trips safely."""
    return json.loads(model.model_dump_json())


def _model_from_json(data: dict, model_cls: type[T]) -> T:
    return model_cls.model_validate_json(json.dumps(data, ensure_ascii=False))


class ProjectStore:
    def __init__(self, conn: sqlite3.Connection | None = None, root: Path | None = None):
        # ``conn`` is accepted for backward compatibility but ignored; project data is
        # stored as JSON files. The glossary still uses the connection.
        _ = conn
        self.root = root or settings.projects_dir

    def _project_dir(self, project_id: str) -> Path:
        validate_safe_id(project_id, label="project_id")
        return self.root / project_id

    def _project_json_path(self, project_id: str) -> Path:
        return self._project_dir(project_id) / "project.json"

    def _stage_path(self, project_id: str, stage: str) -> Path:
        return self._project_dir(project_id) / f"stage_{stage}.json"

    def _artifacts_path(self, project_id: str) -> Path:
        return self._project_dir(project_id) / "artifacts.json"

    def _run_log_path(self, project_id: str) -> Path:
        return self._project_dir(project_id) / "run_log.json"

    def _checkpoint_path(self, project_id: str, name: str) -> Path:
        validate_safe_id(name, label="checkpoint")
        return self._project_dir(project_id) / f"checkpoint_{name}.json"

    def _read_project(self, project_id: str) -> dict:
        path = self._project_json_path(project_id)
        if not path.exists():
            raise KeyError(f"Project '{project_id}' not found")
        return json.loads(path.read_text(encoding="utf-8"))

    # --- projects ---------------------------------------------------------
    def create(self, project_id: str, name: str, config: PipelineConfig | None = None) -> None:
        self.workdir(project_id)  # ensure dir
        data = {
            "id": project_id,
            "name": name,
            "status": "created",
            "created_at": datetime.now().isoformat(),
            "config": config.model_dump_json() if config else None,
        }
        _atomic_write_json(self._project_json_path(project_id), data)

    def get_project(self, project_id: str) -> dict:
        """Return project metadata as a plain dict (for status/status APIs)."""
        return self._read_project(project_id)

    def delete_project(self, project_id: str) -> None:
        """Delete a project and all of its on-disk data."""
        import shutil

        d = self._project_dir(project_id)
        if d.exists():
            shutil.rmtree(d)

    def save_config(self, project_id: str, config: PipelineConfig) -> None:
        data = self._read_project(project_id)
        data["config"] = config.model_dump_json()
        _atomic_write_json(self._project_json_path(project_id), data)

    def update_status(self, project_id: str, status: str) -> None:
        data = self._read_project(project_id)
        data["status"] = status
        _atomic_write_json(self._project_json_path(project_id), data)

    def get_config(self, project_id: str) -> PipelineConfig | None:
        data = self._read_project(project_id)
        cfg = data.get("config")
        if not cfg:
            return None
        return PipelineConfig.model_validate_json(cfg)

    def list_projects(self) -> list[dict]:
        projects: list[dict] = []
        if not self.root.exists():
            return projects
        for d in self.root.iterdir():
            if not d.is_dir():
                continue
            path = d / "project.json"
            if not path.exists():
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            projects.append(
                {
                    "id": data.get("id", d.name),
                    "name": data.get("name", d.name),
                    "status": data.get("status", "created"),
                    "created_at": data.get("created_at", ""),
                }
            )
        projects.sort(key=lambda p: p.get("created_at", ""), reverse=True)
        return projects

    def workdir(self, project_id: str) -> str:
        d = self._project_dir(project_id)
        d.mkdir(parents=True, exist_ok=True)
        return str(d)

    # --- per-stage intermediate results (resume / single-stage rerun) -----
    def save_stage(self, project_id: str, stage: str, model: BaseModel) -> None:
        """Backward-compatible: save a single Transcript as the default variant."""
        self.save_stage_variants(project_id, stage, {"default": model})

    def load_stage(self, project_id: str, stage: str, model_cls: type[T]) -> T:
        """Backward-compatible: load the default/single variant."""
        variants = self.load_stage_variants(project_id, stage, model_cls)
        if "default" in variants:
            return variants["default"]
        if len(variants) == 1:
            return next(iter(variants.values()))
        raise KeyError(
            f"Stage '{stage}' for project {project_id} has multiple variants; "
            "use load_stage_variants() to select one."
        )

    def save_stage_variants(
        self,
        project_id: str,
        stage: str,
        variants: dict[str, BaseModel],
    ) -> None:
        """Save a map of named variants (e.g. {'my': Transcript, 'th': Transcript})."""
        path = self._stage_path(project_id, stage)
        container = {name: _model_to_json(model) for name, model in variants.items()}
        _atomic_write_json(path, container)

    def load_stage_variants(
        self,
        project_id: str,
        stage: str,
        model_cls: type[T],
    ) -> dict[str, T]:
        """Load a map of named variants. Falls back to treating the file as a single model."""
        path = self._stage_path(project_id, stage)
        if not path.exists():
            raise KeyError(f"No saved '{stage}' result for project {project_id}")
        raw = json.loads(path.read_text(encoding="utf-8"))

        # Backward compatibility: old stage files stored a single model directly.
        if not isinstance(raw, dict) or "segments" in raw or "source_kind" in raw:
            return {"default": _model_from_json(raw, model_cls)}

        return {name: _model_from_json(data, model_cls) for name, data in raw.items()}

    def has_stage(self, project_id: str, stage: str) -> bool:
        return self._stage_path(project_id, stage).exists()

    def update_segment(
        self,
        project_id: str,
        stage: str,
        segment_id: str,
        text: str | None = None,
        meta: dict | None = None,
    ) -> Transcript:
        """Update a single segment in the default/single stage transcript and persist it."""
        transcript = self.load_stage(project_id, stage, Transcript)
        for seg in transcript.segments:
            if seg.id == segment_id:
                if text is not None:
                    seg.text = text
                if meta is not None:
                    seg.meta = {**seg.meta, **meta}
                break
        else:
            raise KeyError(f"Segment '{segment_id}' not found in stage '{stage}'")
        self.save_stage(project_id, stage, transcript)
        return transcript


    # --- durable checkpoints ---------------------------------------------
    def save_checkpoint(self, project_id: str, name: str, data: dict) -> None:
        _atomic_write_json(self._checkpoint_path(project_id, name), data)

    def load_checkpoint(self, project_id: str, name: str) -> dict | None:
        path = self._checkpoint_path(project_id, name)
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def clear_checkpoint(self, project_id: str, name: str) -> None:
        path = self._checkpoint_path(project_id, name)
        if path.exists():
            path.unlink()

    # --- artifacts --------------------------------------------------------
    def save_artifact(self, project_id: str, fmt: str, path: str) -> None:
        artifacts_path = self._artifacts_path(project_id)
        data: dict
        if artifacts_path.exists():
            data = json.loads(artifacts_path.read_text(encoding="utf-8"))
        else:
            data = {}
        data[fmt] = {"path": path, "created_at": datetime.now().isoformat()}
        _atomic_write_json(artifacts_path, data)

    def list_artifacts(self, project_id: str) -> dict[str, str]:
        artifacts_path = self._artifacts_path(project_id)
        if not artifacts_path.exists():
            return {}
        data = json.loads(artifacts_path.read_text(encoding="utf-8"))
        return {fmt: info["path"] for fmt, info in data.items() if isinstance(info, dict)}

    def list_artifact_meta(self, project_id: str) -> dict[str, dict]:
        """Return artifact metadata dict: ``{format: {path, created_at}}``."""
        artifacts_path = self._artifacts_path(project_id)
        if not artifacts_path.exists():
            return {}
        data = json.loads(artifacts_path.read_text(encoding="utf-8"))
        return {fmt: info for fmt, info in data.items() if isinstance(info, dict)}

    # --- run log ----------------------------------------------------------
    def save_run_log(self, project_id: str, events: list[dict]) -> None:
        """Persist a snapshot of progress events for diagnostics."""
        _atomic_write_json(self._run_log_path(project_id), {"events": events})

    def load_run_log(self, project_id: str) -> list[dict]:
        """Load the persisted run log, or an empty list if none exists."""
        path = self._run_log_path(project_id)
        if not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data.get("events", []) if isinstance(data, dict) else []
        except (json.JSONDecodeError, OSError):
            return []
