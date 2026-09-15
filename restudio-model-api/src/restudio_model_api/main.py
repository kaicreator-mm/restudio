from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import settings
from .routers import (
    router_align,
    router_asr,
    router_diar,
    router_llm,
    router_sep,
    router_stretch,
    router_tts,
    router_vad,
)
from .routers.admin import router_admin


app = FastAPI(title="restudio Model API", version="0.2.0")


@app.middleware("http")
async def global_api_key_boundary(request: Request, call_next):
    """Protect every capability endpoint, including /files, LLM and admin.

    /health and CORS preflight remain anonymous so supervisors and browsers can
    probe the service. When MODEL_API_API_KEY is empty the local service stays
    backward compatible and authentication is disabled.
    """
    if request.method == "OPTIONS" or request.url.path == "/health" or not settings.api_key:
        return await call_next(request)
    auth = request.headers.get("authorization", "")
    if not auth.startswith("Bearer "):
        return JSONResponse(status_code=401, content={"detail": "Missing API key"})
    if auth[7:] != settings.api_key:
        return JSONResponse(status_code=403, content={"detail": "Invalid API key"})
    return await call_next(request)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/files", StaticFiles(directory=settings.output_dir), name="files")

_SERVICE_MAP = {
    "asr": router_asr,
    "align": router_align,
    "tts": router_tts,
    "stretch": router_stretch,
    "sep": router_sep,
    "vad": router_vad,
    "diar": router_diar,
    "llm": router_llm,
}

for _service in settings.services:
    if _service in _SERVICE_MAP:
        app.include_router(_SERVICE_MAP[_service])

# Admin (engine load status / manual unload) is always available.
app.include_router(router_admin)


@app.get("/health")
async def health() -> dict[str, object]:
    return {"status": "ok", "services": settings.services}


def run() -> None:
    """Entrypoint for `python -m restudio_model_api` or the console script."""
    import uvicorn

    uvicorn.run("restudio_model_api.main:app", host="0.0.0.0", port=8000, reload=False)


if __name__ == "__main__":
    run()
