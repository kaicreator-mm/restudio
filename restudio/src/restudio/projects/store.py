"""ProjectStore — persistence that makes the pipeline resumable and re-runnable.

Project metadata, stage results, current-run output results and artifact index are
stored under ``{root}/{project_id}/``.  The store records CURRENT execution state;
versioned product state lives in the vNext metadata store.
"""

from __future__ import annotations

import json
import re
import sqlite3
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
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    tmp.replace(path)


def _read_json_dict(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def _model_to_json(model: BaseModel) -> dict:
    return json.loads(model.model_dump_json())


def _model_from_json(data: dict, model_cls: type[T]) -> T:
    return model_cls.model_validate_json(json.dumps(data, ensure_ascii=False))


class ProjectStore:
    def __init__(self, conn: sqlite3.Connection | None = None, root: Path | None = None):
        # ``conn`` is retained for backward compatibility; project state is file-based.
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

    def _output_results_path(self, project_id: str) -> Path:
        return self._project_dir(project_id) / "output_results.json"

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
        self.workdir(project_id)
        data = {
            "id": project_id,
            "name": name,
            "status": "created",
            "created_at": datetime.now().isoformat(),
            "config": config.model_dump_json() if config else None,
        }
        _atomic_write_json(self._project_json_path(project_id), data)

    def get_project(self, project_id: str) -> dict:
        return self._read_project(project_id)

    def delete_project(self, project_id: str) -> None:
        import shutil

        directory = self._project_dir(project_id)
        if directory.exists():
            shutil.rmtree(directory)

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
        config = data.get("config")
        if not config:
            return None
        return PipelineConfig.model_validate_json(config)

    def list_projects(self) -> list[dict]:
        items: list[dict] = []
        if not self.root.exists():
            return items
        for directory in self.root.iterdir():
            if not directory.is_dir():
                continue
            path = directory / "project.json"
            if not path.exists():
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            items.append(
                {
                    "id": data.get("id", directory.name),
                    "name": data.get("name", directory.name),
                    "status": data.get("status", "created"),
                    "created_at": data.get("created_at", ""),
                }
            )
        items.sort(key=lambda item: item.get("created_at", ""), reverse=True)
        return items

    def workdir(self, project_id: str) -> str:
        directory = self._project_dir(project_id)
        directory.mkdir(parents=True, exist_ok=True)
        return str(directory)

    # --- per-stage intermediate results ----------------------------------
    def save_stage(self, project_id: str, stage: str, model: BaseModel) -> None:
        self.save_stage_variants(project_id, stage, {"default": model})

    def load_stage(self, project_id: str, stage: str, model_cls: type[T]) -> T:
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
        container = {name: _model_to_json(model) for name, model in variants.items()}
        _atomic_write_json(self._stage_path(project_id, stage), container)

    def load_stage_variants(
        self,
        project_id: str,
        stage: str,
        model_cls: type[T],
    ) -> dict[str, T]:
        path = self._stage_path(project_id, stage)
        if not path.exists():
            raise KeyError(f"No saved '{stage}' result for project {project_id}")
        raw = json.loads(path.read_text(encoding="utf-8"))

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
        transcript = self.load_stage(project_id, stage, Transcript)
        for segment in transcript.segments:
            if segment.id == segment_id:
                if text is not None:
                    segment.text = text
                if meta is not None:
                    segment.meta = {**segment.meta, **meta}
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

    # --- current T2X results + artifacts ---------------------------------
    def prepare_output_run(self, project_id: str, formats: list[str]) -> None:
        """Remove stale evidence for outputs that are about to be re-rendered.

        Physical files are intentionally left in the workdir for diagnostics, but
        they are removed from the authoritative current artifact/result indexes so
        a failed re-run can never inherit success from an older execution.
        """
        selected = set(formats)
        artifacts_path = self._artifacts_path(project_id)
        artifacts = _read_json_dict(artifacts_path)
        for format in selected:
            artifacts.pop(format, None)
        _atomic_write_json(artifacts_path, artifacts)

        results_path = self._output_results_path(project_id)
        results = _read_json_dict(results_path)
        for format in selected:
            results.pop(format, None)
        _atomic_write_json(results_path, results)

    def save_output_result(
        self,
        project_id: str,
        format: str,
        *,
        status: str,
        provider: str,
        artifact: str | None = None,
        error_type: str | None = None,
        error: str | None = None,
    ) -> None:
        path = self._output_results_path(project_id)
        data = _read_json_dict(path)
        data[format] = {
            "status": status,
            "provider": provider,
            "artifact": artifact,
            "error_type": error_type,
            "error": error,
            "updated_at": datetime.now().isoformat(),
        }
        _atomic_write_json(path, data)

    def list_output_results(self, project_id: str) -> dict[str, dict]:
        data = _read_json_dict(self._output_results_path(project_id))
        return {format: info for format, info in data.items() if isinstance(info, dict)}

    def save_artifact(self, project_id: str, format: str, path: str) -> None:
        artifacts_path = self._artifacts_path(project_id)
        data = _read_json_dict(artifacts_path)
        data[format] = {"path": path, "created_at": datetime.now().isoformat()}
        _atomic_write_json(artifacts_path, data)

    def list_artifacts(self, project_id: str) -> dict[str, str]:
        data = _read_json_dict(self._artifacts_path(project_id))
        return {
            format: info["path"]
            for format, info in data.items()
            if isinstance(info, dict) and isinstance(info.get("path"), str)
        }

    def list_artifact_meta(self, project_id: str) -> dict[str, dict]:
        data = _read_json_dict(self._artifacts_path(project_id))
        return {format: info for format, info in data.items() if isinstance(info, dict)}

    # --- run log ----------------------------------------------------------
    def save_run_log(self, project_id: str, events: list[dict]) -> None:
        _atomic_write_json(self._run_log_path(project_id), {"events": events})

    def load_run_log(self, project_id: str) -> list[dict]:
        path = self._run_log_path(project_id)
        if not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data.get("events", []) if isinstance(data, dict) else []
        except (json.JSONDecodeError, OSError):
            return []
