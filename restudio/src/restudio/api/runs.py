"""Run registry REST routes (B3)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from restudio.deps import run_manager

router = APIRouter(prefix="/api", tags=["runs"])


@router.get("/runs")
def list_runs() -> dict:
    """Newest-first registry of pipeline runs (run_id, project_id, status)."""
    return {"runs": run_manager.list_runs()}


@router.get("/queue")
def get_queue() -> dict:
    """The batch queue (D1): the single active run plus runs waiting in line."""
    return run_manager.queue_state()


@router.post("/runs/{run_id}/cancel")
def cancel_run(run_id: str) -> dict:
    if not run_manager.cancel(run_id):
        raise HTTPException(
            status_code=404,
            detail=f"Run '{run_id}' not found or already finished",
        )
    return {"ok": True, "run_id": run_id}
