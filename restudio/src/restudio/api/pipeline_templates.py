"""Pipeline template REST routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from restudio.contracts.pipeline_template import PipelineTemplate
from restudio.deps import pipeline_templates

router = APIRouter(prefix="/api/pipeline-templates", tags=["pipeline-templates"])


class CreatePipelineTemplate(BaseModel):
    id: str
    name: str
    description: str = ""


@router.get("")
def list_templates() -> dict:
    return {"templates": pipeline_templates.list_all()}


@router.post("")
def create_template(body: CreatePipelineTemplate) -> dict:
    if pipeline_templates.get(body.id):
        raise HTTPException(status_code=409, detail=f"Template '{body.id}' already exists")
    pipeline_templates.create(
        PipelineTemplate(
            id=body.id,
            name=body.name,
            description=body.description,
            x2t={"enabled": True, "provider": "faster_whisper", "params": {}},
            t2t=[],
            pause_after_x2t=True,
            t2x=[],
        )
    )
    return {"ok": True, "id": body.id}


@router.get("/{template_id}")
def get_template(template_id: str) -> dict:
    tmpl = pipeline_templates.get(template_id)
    if not tmpl:
        raise HTTPException(status_code=404, detail=f"Template '{template_id}' not found")
    return {"template": tmpl.model_dump()}


@router.put("/{template_id}")
def update_template(template_id: str, template: PipelineTemplate) -> dict:
    if template_id != template.id:
        raise HTTPException(status_code=400, detail="Path id does not match body id")
    pipeline_templates.update(template)
    return {"ok": True}


@router.delete("/{template_id}")
def delete_template(template_id: str) -> dict:
    pipeline_templates.delete(template_id)
    return {"ok": True}
