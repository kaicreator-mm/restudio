"""Project + provider REST routes."""

from __future__ import annotations
import os
import zipfile
from io import BytesIO
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from restudio.contracts.pipeline import InputSpec, PipelineConfig
from restudio.contracts.segment import SourceKind, Transcript
from restudio.deps import glossaries, pipeline_templates, projects, run_manager
from restudio.pipeline.events import Stage
from restudio.providers import registry

router = APIRouter(prefix="/api", tags=["projects"])


class CreateProject(BaseModel):
    project_id: str
    name: str
    pipeline_template_id: str | None = None
    glossary_template_id: str | None = None
    input_type: str = "video"
    input_path: str = ""


class ProofreadSegment(BaseModel):
    text: str | None = None
    meta: dict | None = None
    glossary_source: str | None = None
    glossary_target: str | None = None
    glossary_target_lang: str = ""  # '' = language-neutral term


class SegmentUpdate(BaseModel):
    id: str
    text: str | None = None
    meta: dict | None = None


class BulkSegmentUpdate(BaseModel):
    segments: list[SegmentUpdate]


@router.put("/projects/{project_id}/stage/{stage}/segment/{segment_id}")
def proofread_segment(
    project_id: str, stage: str, segment_id: str, body: ProofreadSegment
) -> dict:
    """Update a segment during proofreading and optionally write back a glossary term."""
    transcript = projects.update_segment(
        project_id, stage, segment_id, text=body.text, meta=body.meta
    )
    if body.glossary_source and body.glossary_target:
        # Passive accumulation: a corrected term becomes part of the glossary.
        # We need the glossary_id from the project's config to know where to write.
        config = projects.get_config(project_id)
        glossary_id = config.glossary_id if config else None
        if glossary_id:
            glossaries.upsert_term(
                glossary_id, body.glossary_source, body.glossary_target, body.glossary_target_lang
            )
    return {"ok": True, "segment_count": len(transcript.segments)}


@router.get("/providers")
def list_providers() -> dict:
    """Populate provider dropdowns. UI renders each node's config form from the
    selected provider's param_schema (config follows implementation)."""
    out: dict = {"providers": registry.list_providers(), "schemas": {}}
    # Expose param schemas so the UI can render the right fields per provider.
    for stage, getter in (("x2t", registry.get_x2t), ("t2t", registry.get_t2t), ("t2x", registry.get_t2x)):
        out["schemas"][stage] = {}
        for pid in out["providers"][stage]:
            try:
                cls = getter(pid).__class__
                out["schemas"][stage][pid] = [s.model_dump() for s in cls.param_schema()]
            except Exception:
                out["schemas"][stage][pid] = []
    return out


@router.get("/schema/pipeline")
def pipeline_schema() -> dict:
    """Expose the PipelineConfig JSON Schema so the Web UI can auto-generate forms."""
    return PipelineConfig.model_json_schema()


@router.post("/projects")
def create_project(body: CreateProject) -> dict:
    """Create a project. If a pipeline/glossary template is provided, the config is
    copied as a snapshot so future template changes do not affect this project."""
    if body.input_path and not os.path.exists(body.input_path):
        raise HTTPException(status_code=400, detail=f"Input path does not exist: {body.input_path}")

    config: PipelineConfig | None = None

    # Resolve pipeline template snapshot
    if body.pipeline_template_id:
        tmpl = pipeline_templates.get(body.pipeline_template_id)
        if not tmpl:
            raise HTTPException(
                status_code=404,
                detail=f"Pipeline template '{body.pipeline_template_id}' not found",
            )
        input_spec = InputSpec(type=SourceKind(body.input_type), path=body.input_path)
        config = tmpl.to_pipeline_config(
            body.project_id,
            input_spec,
            glossary_id=body.glossary_template_id,
        )

    # If only glossary template was provided without pipeline template, build a default config
    elif body.glossary_template_id:
        input_spec = InputSpec(type=SourceKind(body.input_type), path=body.input_path)
        config = PipelineConfig(
            project_id=body.project_id,
            input=input_spec,
            glossary_id=body.glossary_template_id,
            x2t={"enabled": True, "provider": "faster_whisper", "params": {}},
            t2t=[],
            pause_after_x2t=True,
            t2x=[],
        )

    projects.create(body.project_id, body.name, config)
    return {"ok": True, "project_id": body.project_id}


@router.get("/projects")
def list_projects() -> dict:
    return {"projects": projects.list_projects()}


@router.get("/projects/{project_id}")
def get_project(project_id: str) -> dict:
    try:
        meta = projects.get_project(project_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    return {
        "project": meta,
        "config": (c.model_dump() if (c := projects.get_config(project_id)) else None),
        "artifacts": projects.list_artifact_meta(project_id),
    }


@router.delete("/projects/{project_id}")
def delete_project(project_id: str) -> dict:
    projects.delete_project(project_id)
    return {"ok": True}


@router.post("/projects/{project_id}/cancel")
def cancel_project_run(project_id: str) -> dict:
    """Cancel the project's active run (running or paused)."""
    if not run_manager.cancel_project(project_id):
        raise HTTPException(
            status_code=404,
            detail=f"No active run for project '{project_id}'",
        )
    return {"ok": True, "project_id": project_id}


@router.get("/projects/{project_id}/status")
def get_project_status(project_id: str) -> dict:
    """Return the project's runtime status: completed stages, current stage, artifacts."""
    try:
        meta = projects.get_project(project_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    stages_completed: list[str] = []
    for stage in ["x2t", "t2t"]:
        if projects.has_stage(project_id, stage):
            stages_completed.append(stage)

    if "t2t" in stages_completed:
        current_stage = "t2x"
    elif "x2t" in stages_completed:
        current_stage = "t2t" if not projects.has_stage(project_id, "t2t") else "t2x"
    else:
        current_stage = "x2t"

    return {
        "project_id": project_id,
        "name": meta.get("name", project_id),
        "status": meta.get("status", "created"),
        "stages_completed": stages_completed,
        "current_stage": current_stage,
        "artifacts": projects.list_artifact_meta(project_id),
        "config": (c.model_dump() if (c := projects.get_config(project_id)) else None),
    }


@router.put("/projects/{project_id}/config")
def save_config(project_id: str, config: PipelineConfig) -> dict:
    projects.save_config(project_id, config)
    return {"ok": True}


@router.get("/projects/{project_id}/stage/{stage}")
def get_stage(project_id: str, stage: str) -> dict:
    """Get the full transcript for a saved stage (used by proofreading UIs)."""
    if not projects.has_stage(project_id, stage):
        raise HTTPException(status_code=404, detail=f"Stage '{stage}' not found for project '{project_id}'")
    transcript = projects.load_stage(project_id, stage, Transcript)
    return transcript.model_dump(mode="json")


@router.put("/projects/{project_id}/stage/{stage}/segments")
def update_segments_batch(project_id: str, stage: str, body: BulkSegmentUpdate) -> dict:
    """Bulk update segments during proofreading."""
    if not projects.has_stage(project_id, stage):
        raise HTTPException(status_code=404, detail=f"Stage '{stage}' not found for project '{project_id}'")
    transcript = projects.load_stage(project_id, stage, Transcript)
    seg_map = {s.id: s for s in transcript.segments}
    for update in body.segments:
        seg = seg_map.get(update.id)
        if seg is None:
            raise HTTPException(status_code=404, detail=f"Segment '{update.id}' not found")
        if update.text is not None:
            seg.text = update.text
        if update.meta is not None:
            seg.meta = {**seg.meta, **update.meta}
    projects.save_stage(project_id, stage, transcript)
    return {"ok": True, "segment_count": len(transcript.segments)}


@router.get("/projects/{project_id}/artifacts")
def list_artifacts(project_id: str) -> dict:
    """List artifact metadata for a project."""
    return {"artifacts": projects.list_artifact_meta(project_id)}


@router.get("/projects/{project_id}/run-log")
def get_run_log(project_id: str) -> dict:
    """Return the persisted progress-event log for the last run."""
    try:
        projects.get_project(project_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    return {"events": projects.load_run_log(project_id)}


@router.get("/projects/{project_id}/glossary-terms")
def get_project_glossary_terms(project_id: str, target_lang: str | None = None) -> dict:
    """Return the glossary terms attached to this project, if any.

    With ``?target_lang=`` the view merges language-neutral terms with that
    language's specific terms (specific wins), mirroring what the pipeline
    injects for that variant.
    """
    try:
        projects.get_project(project_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    config = projects.get_config(project_id)
    glossary_id = config.glossary_id if config else None
    terms = glossaries.get_terms(glossary_id, target_lang) if glossary_id else {}
    return {"glossary_id": glossary_id, "terms": terms}


@router.get("/projects/{project_id}/artifacts/{format}/download")
def download_artifact(project_id: str, format: str) -> FileResponse:
    """Download a produced artifact by format."""
    try:
        projects.get_project(project_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    artifacts = projects.list_artifacts(project_id)
    path_str = artifacts.get(format)
    if not path_str:
        raise HTTPException(status_code=404, detail=f"Artifact format '{format}' not found")

    path = Path(path_str)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Artifact file not found: {path_str}")

    # Basic path-safety: the file must live inside the project directory.
    project_dir = Path(projects.workdir(project_id)).resolve()
    if not path.resolve().is_relative_to(project_dir):
        raise HTTPException(status_code=400, detail="Invalid artifact path")

    return FileResponse(
        path=str(path),
        media_type="application/octet-stream",
        filename=f"{project_id}_{format}{path.suffix}",
    )


@router.get("/projects/{project_id}/export")
def export_project(project_id: str) -> StreamingResponse:
    """Export all produced artifacts as a zip bundle."""
    try:
        projects.get_project(project_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    artifacts = projects.list_artifact_meta(project_id)
    if not artifacts:
        raise HTTPException(status_code=404, detail="No artifacts to export")

    project_dir = Path(projects.workdir(project_id)).resolve()
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for fmt, info in artifacts.items():
            path = Path(info["path"])
            if not path.exists():
                continue
            resolved = path.resolve()
            if not resolved.is_relative_to(project_dir):
                continue
            arcname = f"{project_id}/{fmt}{path.suffix}"
            zf.write(resolved, arcname)

    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={project_id}.zip"},
    )


@router.post("/projects/{project_id}/rerun")
def rerun_stage(project_id: str, body: dict) -> dict:
    """Request a single-stage rerun. The client must then call /ws/run with
    start_stage set to the returned stage."""
    try:
        projects.get_project(project_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    stage = body.get("stage")
    if stage not in ("x2t", "t2t", "t2x"):
        raise HTTPException(status_code=400, detail=f"Invalid stage: {stage}")

    # If the requested stage has no saved upstream output, refuse rather than
    # recompute unexpectedly.
    if stage == "t2t" and not projects.has_stage(project_id, Stage.X2T.value):
        raise HTTPException(status_code=400, detail="No saved X2T output to rerun from")
    if stage == "t2x" and not projects.has_stage(project_id, Stage.T2T.value):
        raise HTTPException(status_code=400, detail="No saved T2T output to rerun from")

    return {"ok": True, "project_id": project_id, "start_stage": stage}
