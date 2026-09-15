"""Voice asset REST routes (D2)."""

from __future__ import annotations

import os

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from restudio.contracts.voice_asset import VoiceAsset
from restudio.deps import voices

router = APIRouter(prefix="/api/voices", tags=["voices"])


class VoiceBody(BaseModel):
    id: str | None = None  # required on create; ignored on update (path carries it)
    name: str
    description: str = ""
    language: str = ""
    ref_audio_path: str
    ref_text: str = ""


def _validate_path(path: str) -> None:
    if not path or not os.path.exists(path):
        raise HTTPException(
            status_code=400,
            detail=f"ref_audio_path does not exist: {path!r}",
        )


@router.get("")
def list_voices() -> dict:
    return {"voices": voices.list_all()}


@router.post("")
def create_voice(body: VoiceBody) -> dict:
    if not body.id:
        raise HTTPException(status_code=400, detail="id is required")
    if voices.get(body.id):
        raise HTTPException(status_code=409, detail=f"Voice '{body.id}' already exists")
    _validate_path(body.ref_audio_path)
    voices.create(VoiceAsset(
        id=body.id,
        name=body.name,
        description=body.description,
        language=body.language,
        ref_audio_path=body.ref_audio_path,
        ref_text=body.ref_text,
    ))
    return {"ok": True, "id": body.id}


@router.get("/{voice_id}")
def get_voice(voice_id: str) -> dict:
    voice = voices.get(voice_id)
    if voice is None:
        raise HTTPException(status_code=404, detail=f"Voice '{voice_id}' not found")
    return {"voice": voice.model_dump()}


@router.put("/{voice_id}")
def update_voice(voice_id: str, body: VoiceBody) -> dict:
    existing = voices.get(voice_id)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Voice '{voice_id}' not found")
    _validate_path(body.ref_audio_path)
    voices.update(VoiceAsset(
        id=voice_id,
        name=body.name,
        description=body.description,
        language=body.language,
        ref_audio_path=body.ref_audio_path,
        ref_text=body.ref_text,
        created_at=existing.created_at,
    ))
    return {"ok": True, "id": voice_id}


@router.delete("/{voice_id}")
def delete_voice(voice_id: str) -> dict:
    voices.delete(voice_id)
    return {"ok": True}
