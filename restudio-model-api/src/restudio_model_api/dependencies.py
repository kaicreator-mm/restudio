from __future__ import annotations

from fastapi import Header, HTTPException

from .config import settings
from .engines import (
    ASREngine,
    AlignEngine,
    DiarizationEngine,
    LLMProxy,
    SeparationEngine,
    StretchEngine,
    TTSEngine,
    VADEngine,
    VoxCPMTTSEngine,
)
from .engines.manager import EngineManager

# One manager per heavy engine: lazy load, idle unload, and (for TTS) model
# swapping between Qwen3-TTS and VoxCPM2 without restarting the service.
asr_manager = EngineManager(
    "asr",
    ASREngine,
    {
        "model_id": settings.asr_model,
        "device": settings.device,
        "dtype": settings.dtype,
        "max_new_tokens": settings.max_new_tokens,
    },
    settings.idle_timeout_seconds,
)
align_manager = EngineManager(
    "align",
    AlignEngine,
    {"model_id": settings.align_model, "device": settings.device, "dtype": settings.dtype},
    settings.idle_timeout_seconds,
)
stretch_manager = EngineManager("stretch", StretchEngine, {}, settings.idle_timeout_seconds)
sep_manager = EngineManager("sep", SeparationEngine, {}, settings.idle_timeout_seconds)
vad_manager = EngineManager("vad", VADEngine, {}, settings.idle_timeout_seconds)
diar_manager = EngineManager("diar", DiarizationEngine, {}, settings.idle_timeout_seconds)
llm_proxy = LLMProxy(settings.llm_base_url, settings.llm_api_key)

#: /tts `model` field aliases -> checkpoint ids. Unknown values are treated as
#: raw HF checkpoint ids.
_TTS_ALIASES = {
    "qwen3-tts": settings.tts_model,
    "qwen3": settings.tts_model,
    "tts-1": settings.tts_model,  # legacy restudio default
    "voxcpm2": settings.voxcpm_model,
    "voxcpm": settings.voxcpm_model,
}


def resolve_tts_model(name: str | None) -> str | None:
    """Map a /tts `model` field value to a checkpoint id (None = service default)."""
    if not name or not name.strip():
        return None
    return _TTS_ALIASES.get(name.strip().lower(), name.strip())


def _tts_factory(model_id: str, device: str, dtype: str):
    """Pick the engine class for a checkpoint: VoxCPM2 gets its own wrapper."""
    if model_id == settings.voxcpm_model:
        return VoxCPMTTSEngine(model_id, device, dtype)
    return TTSEngine(model_id, device, dtype)


tts_manager = EngineManager(
    "tts",
    _tts_factory,
    {"model_id": settings.tts_model, "device": settings.device, "dtype": settings.dtype},
    settings.idle_timeout_seconds,
)


def get_asr_engine() -> ASREngine:
    return asr_manager.get()


def get_align_engine() -> AlignEngine:
    return align_manager.get()


def get_tts_engine(model_id: str | None = None):
    """Current TTS engine; pass a checkpoint id to swap models (idle-safe)."""
    if model_id:
        return tts_manager.get(model_id=model_id)
    return tts_manager.get()


def get_stretch_engine() -> StretchEngine:
    return stretch_manager.get()


def get_sep_engine() -> SeparationEngine:
    return sep_manager.get()


def get_vad_engine() -> VADEngine:
    return vad_manager.get()


def get_diar_engine() -> DiarizationEngine:
    return diar_manager.get()


def get_llm_proxy() -> LLMProxy:
    return llm_proxy


def require_api_key(authorization: str | None = Header(default=None)) -> None:
    """Optional simple Bearer token check shared by all endpoints."""
    if not settings.api_key:
        return
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing API key")
    if authorization[7:] != settings.api_key:
        raise HTTPException(status_code=403, detail="Invalid API key")
