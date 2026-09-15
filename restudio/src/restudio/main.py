"""FastAPI entrypoint.

REST (api/) handles CRUD + glossary + provider discovery + run registry.
WebSocket /ws/run streams a pipeline run's progress events live (F9.3 — WebSocket,
not gRPC; gRPC is a V1 remote-compute concern).

The run itself is owned by the RunManager, NOT by the WebSocket (B3): the client
starts a run and subscribes to it, or attaches to an already active/paused run.
Disconnecting only unsubscribes — the run keeps going, and the client can
reconnect and attach again, replaying the event log it missed.

Run:  uvicorn restudio.main:app --reload
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from restudio.api import glossary, pipeline_templates, projects, runs, voices, vnext
from restudio.config import settings
from restudio.contracts.pipeline import PipelineConfig
from restudio.deps import run_manager
from restudio.pipeline.events import Stage

logger = logging.getLogger(__name__)

app = FastAPI(title="restudio", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.ui_origin, "http://localhost:1420"],  # vite / tauri dev
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(projects.router)
app.include_router(glossary.router)
app.include_router(pipeline_templates.router)
app.include_router(runs.router)
app.include_router(voices.router)
app.include_router(vnext.router)


@app.exception_handler(ValueError)
async def value_error_handler(_: Request, exc: ValueError) -> JSONResponse:
    # Domain validation (notably safe path-derived identifiers) should never
    # surface as an internal server error.
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.get("/health")
def health() -> dict:
    return {"ok": True, "service": "restudio"}


@app.websocket("/ws/run")
async def ws_run(ws: WebSocket) -> None:
    """Start or attach to a run, then stream its events.

    Inbound JSON (one message):
      { "config": {...PipelineConfig...},          # start a new run
        "start_stage": "x2t|t2t|t2x" | null,
        "resume_past_pause": false }
      — or —
      { "attach": "<project_id>" }                 # subscribe to the project's
                                                   # active/paused run (replay + live)

    Outbound: first ``{"type": "run_info", "run_id", "status"}``, then progress
    events. Disconnecting does NOT cancel the run.
    """
    await ws.accept()
    try:
        msg = await ws.receive_json()

        if "attach" in msg:
            run = run_manager.attach(msg["attach"])
            if run is None:
                await ws.send_json(
                    {"type": "error", "message": f"No active run for project '{msg['attach']}'"}
                )
                return
        else:
            config = PipelineConfig.model_validate(msg["config"])
            start_stage = Stage(msg["start_stage"]) if msg.get("start_stage") else None
            resume = bool(msg.get("resume_past_pause", False))
            try:
                run = run_manager.start(
                    config, start_stage=start_stage, resume_past_pause=resume
                )
            except RuntimeError as exc:  # project already has an active run
                await ws.send_json({"type": "error", "message": str(exc)})
                return

        await ws.send_json({"type": "run_info", "run_id": run.run_id, "status": run.status.value})
        async for ev in run_manager.events(run):
            await ws.send_json(ev.model_dump(mode="json"))
    except WebSocketDisconnect:
        return  # run continues without us
    except Exception as exc:  # surface errors to the client before closing
        logger.exception("ws_run error")
        try:
            await ws.send_json({"type": "error", "message": str(exc)})
        except Exception:
            pass
    finally:
        await ws.close()
