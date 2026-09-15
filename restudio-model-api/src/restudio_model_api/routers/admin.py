from __future__ import annotations

from fastapi import APIRouter, Query

from ..dependencies import (
    align_manager,
    asr_manager,
    diar_manager,
    llm_proxy,
    sep_manager,
    stretch_manager,
    tts_manager,
    vad_manager,
)

router_admin = APIRouter(prefix="/admin", tags=["admin"])

_MANAGERS = {
    "asr": asr_manager,
    "align": align_manager,
    "tts": tts_manager,
    "stretch": stretch_manager,
    "sep": sep_manager,
    "vad": vad_manager,
    "diar": diar_manager,
}


def _status_payload() -> dict[str, object]:
    snapshot: dict[str, object] = {}
    for name, mgr in _MANAGERS.items():
        snapshot[name] = {
            "loaded": mgr.is_loaded,
            "model_id": mgr.current_model_id,
            "idle_for_seconds": (
                round(__import__("time").monotonic() - mgr.last_used, 1)
                if mgr.is_loaded
                else None
            ),
        }
    snapshot["llm"] = {
        "loaded": True,
        "model_id": llm_proxy.base_url,
    }
    return snapshot


@router_admin.get("/status")
async def status() -> dict[str, object]:
    return _status_payload()


@router_admin.post("/unload")
async def unload(service: str | None = Query(default=None, description="Service name, e.g. 'asr'. Omit to unload all.")) -> dict[str, object]:
    unloaded: list[str] = []
    for name, mgr in _MANAGERS.items():
        if service is None or service == name:
            if mgr.is_loaded:
                mgr.unload()
                unloaded.append(name)
    return {"unloaded": unloaded or None, "status": _status_payload()}
