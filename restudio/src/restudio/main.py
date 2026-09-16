"""FastAPI entrypoint.

REST (api/) handles CRUD + glossary + provider discovery + run registry.
WebSocket /ws/run streams a pipeline run's progress events live.

The run itself is owned by the RunManager, not by the WebSocket: disconnecting
only unsubscribes. A client can reconnect and attach again, replaying the event
log it missed.

Run:  uvicorn restudio.main:app --reload
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from restudio.api import glossary, pipeline_templates, projects, runs, voices, vnext
from restudio.config import settings
from restudio.contracts.pipeline import PipelineConfig
from restudio.contracts.segment import Transcript
from restudio.contracts.vnext import ReviewStatus
from restudio.deps import projects as project_store
from restudio.deps import run_manager, vnext_store
from restudio.pipeline.events import Stage

logger = logging.getLogger(__name__)

app = FastAPI(title="restudio", version="0.3.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.ui_origin, "http://localhost:1420"],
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
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.get("/health")
def health() -> dict:
    return {"ok": True, "service": "restudio", "version": "0.3.0"}


def _blocking_review_ids(project_id: str) -> list[str]:
    """Return unresolved reviews for the persisted T2T review checkpoint, if any."""
    checkpoint = project_store.load_checkpoint(project_id, "t2t_review")
    if not checkpoint:
        return []
    node_id = checkpoint.get("node_id")
    return [
        review.id
        for review in vnext_store.list_reviews(project_id)
        if review.status == ReviewStatus.OPEN
        and (node_id is None or review.details.get("node_id") == node_id)
    ]


def _refresh_review_checkpoint_variants(project_id: str) -> None:
    """Carry the latest human-edited T2T state into the resume checkpoint.

    Review pauses persist both ``stage_t2t`` and a cursor checkpoint. The stage
    file is the editable review surface, so it must win over the checkpoint's
    original snapshot when the user resumes after making corrections.
    """
    checkpoint = project_store.load_checkpoint(project_id, "t2t_review")
    if not checkpoint:
        return
    try:
        variants = project_store.load_stage_variants(project_id, Stage.T2T.value, Transcript)
    except KeyError:
        return
    checkpoint["variants"] = {
        name: transcript.model_dump(mode="json")
        for name, transcript in variants.items()
    }
    project_store.save_checkpoint(project_id, "t2t_review", checkpoint)


@app.websocket("/ws/run")
async def ws_run(ws: WebSocket) -> None:
    """Start or attach to a run, then stream its events.

    Inbound JSON:
      { "config": {...PipelineConfig...},
        "start_stage": "x2t|t2t|t2x" | null,
        "resume_past_pause": false }
      — or —
      { "attach": "<project_id>" }

    Disconnecting does not cancel the run. Starting a run persists the exact
    execution config so Evidence can detect Advanced-mode drift from a compiled
    ProductionPlan instead of crediting a different pipeline to that plan.
    """
    await ws.accept()
    try:
        message = await ws.receive_json()

        if "attach" in message:
            run = run_manager.attach(message["attach"])
            if run is None:
                await ws.send_json(
                    {"type": "error", "message": f"No active run for project '{message['attach']}'"}
                )
                return
        else:
            config = PipelineConfig.model_validate(message["config"])
            start_stage = Stage(message["start_stage"]) if message.get("start_stage") else None
            resume = bool(message.get("resume_past_pause", False))
            if resume:
                blocking_reviews = _blocking_review_ids(config.project_id)
                if blocking_reviews:
                    await ws.send_json(
                        {
                            "type": "error",
                            "message": (
                                "Cannot resume past review while review cases remain open: "
                                + ", ".join(blocking_reviews)
                            ),
                        }
                    )
                    return
                _refresh_review_checkpoint_variants(config.project_id)
            try:
                project_store.save_config(config.project_id, config)
                run = run_manager.start(
                    config,
                    start_stage=start_stage,
                    resume_past_pause=resume,
                )
            except RuntimeError as exc:
                await ws.send_json({"type": "error", "message": str(exc)})
                return

        await ws.send_json(
            {"type": "run_info", "run_id": run.run_id, "status": run.status.value}
        )
        async for event in run_manager.events(run):
            await ws.send_json(event.model_dump(mode="json"))
    except WebSocketDisconnect:
        return
    except Exception as exc:
        logger.exception("ws_run error")
        try:
            await ws.send_json({"type": "error", "message": str(exc)})
        except Exception:
            pass
    finally:
        await ws.close()
