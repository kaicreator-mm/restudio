"""Tests for RunManager (B3): run registry, cancellation, paused state, attach replay."""

from __future__ import annotations

import asyncio
import time

import pytest
from fastapi.testclient import TestClient

from restudio.main import app
from restudio.pipeline.events import EventType
from restudio.pipeline.run_manager import RunManager, RunStatus

from tests.conftest import make_config


@pytest.fixture()
def manager(orch):
    return RunManager(orch)


@pytest.mark.asyncio
async def test_start_run_completes(manager, stores):
    projects, _ = stores
    projects.create("rm1", "RM1")
    run = manager.start(make_config("rm1", pause=False))
    await run.task
    assert run.status == RunStatus.COMPLETED
    assert any(ev.type == EventType.DONE for ev in run.log)
    assert projects.get_project("rm1")["status"] == "completed"


@pytest.mark.asyncio
async def test_concurrent_start_rejected(manager, stores):
    projects, _ = stores
    projects.create("rm2", "RM2")
    run1 = manager.start(make_config("rm2", pause=False))
    with pytest.raises(RuntimeError, match="already has an active run"):
        manager.start(make_config("rm2", pause=False))
    await run1.task


@pytest.mark.asyncio
async def test_cancel_running_run(manager, stores, monkeypatch):
    projects, _ = stores
    projects.create("rm3", "RM3")

    # Make X2T slow enough that we can cancel while the run is mid-flight.
    from restudio.providers.x2t.mock import MockX2T

    def slow_transcribe(self, input_path, source_kind, params, on_progress, workdir=None):
        time.sleep(0.3)
        on_progress("slow mock x2t", 1.0)
        from restudio.contracts.segment import Transcript

        return Transcript(source_kind=source_kind, segments=[])

    monkeypatch.setattr(MockX2T, "transcribe", slow_transcribe)

    run = manager.start(make_config("rm3", pause=False))
    await asyncio.sleep(0.05)  # let the run enter X2T
    assert manager.cancel(run.run_id)
    await run.task
    assert run.status == RunStatus.CANCELLED
    assert projects.get_project("rm3")["status"] == "cancelled"
    assert run.log[-1].type == EventType.CANCELLED
    # Cancelling a finished run reports False.
    assert not manager.cancel(run.run_id)


@pytest.mark.asyncio
async def test_paused_run_attaches_and_replays(manager, stores):
    projects, _ = stores
    projects.create("rm4", "RM4")
    run = manager.start(make_config("rm4", pause=True))
    await run.task
    assert run.status == RunStatus.PAUSED
    assert projects.get_project("rm4")["status"] == "paused"

    attached = manager.attach("rm4")
    assert attached is run
    events = [ev async for ev in manager.events(attached)]
    assert events[-1].type == EventType.PAUSED
    assert events == run.log  # full replay

    # Resuming is a NEW run that finishes the pipeline.
    run2 = manager.start(make_config("rm4", pause=True), resume_past_pause=True)
    await run2.task
    assert run2.status == RunStatus.COMPLETED
    assert projects.get_project("rm4")["status"] == "completed"
    assert manager.attach("rm4") is None  # nothing active anymore


@pytest.mark.asyncio
async def test_cancel_paused_run(manager, stores):
    projects, _ = stores
    projects.create("rm5", "RM5")
    run = manager.start(make_config("rm5", pause=True))
    await run.task
    assert run.status == RunStatus.PAUSED
    assert manager.cancel_project("rm5")
    assert run.status == RunStatus.CANCELLED
    assert run.log[-1].type == EventType.CANCELLED
    assert manager.attach("rm5") is None


@pytest.mark.asyncio
async def test_list_runs_newest_first(manager, stores):
    projects, _ = stores
    projects.create("rm6", "RM6")
    run1 = manager.start(make_config("rm6", pause=False))
    await run1.task
    run2 = manager.start(make_config("rm6", pause=False))
    await run2.task
    runs = manager.list_runs()
    assert [r["run_id"] for r in runs] == [run2.run_id, run1.run_id]


@pytest.mark.asyncio
async def test_live_subscriber_sees_events(manager, stores):
    projects, _ = stores
    projects.create("rm7", "RM7")
    run = manager.start(make_config("rm7", pause=False))
    events = [ev async for ev in manager.events(run)]
    await run.task
    assert any(ev.type == EventType.STAGE_START for ev in events)
    assert events[-1].type == EventType.DONE


# ---- REST endpoints ---------------------------------------------------------

def test_api_list_runs():
    client = TestClient(app)
    r = client.get("/api/runs")
    assert r.status_code == 200
    assert "runs" in r.json()


def test_api_cancel_project_without_active_run():
    client = TestClient(app)
    r = client.post("/api/projects/no_such_project/cancel")
    assert r.status_code == 404


def test_api_queue_endpoint():
    client = TestClient(app)
    r = client.get("/api/queue")
    assert r.status_code == 200
    data = r.json()
    assert "active" in data and "queued" in data


# ---- D1: batch queue (one active run at a time, FIFO) -----------------------

@pytest.mark.asyncio
async def test_runs_are_serialized_fifo(manager, stores, monkeypatch):
    """While one run executes, the next waits in the queue (D1)."""
    projects, _ = stores
    projects.create("q1", "Q1")
    projects.create("q2", "Q2")

    import threading

    from restudio.providers.x2t.mock import MockX2T

    gate = threading.Event()

    def gated_transcribe(self, input_path, source_kind, params, on_progress, workdir=None):
        gate.wait(timeout=5)
        from restudio.contracts.segment import Transcript

        return Transcript(source_kind=source_kind, segments=[])

    monkeypatch.setattr(MockX2T, "transcribe", gated_transcribe)

    run1 = manager.start(make_config("q1", pause=False))
    run2 = manager.start(make_config("q2", pause=False))

    await asyncio.sleep(0.05)
    assert run1.status == RunStatus.RUNNING
    assert run2.status == RunStatus.QUEUED  # waiting behind run1

    queue = manager.queue_state()
    assert queue["active"]["run_id"] == run1.run_id
    assert [q["run_id"] for q in queue["queued"]] == [run2.run_id]

    gate.set()  # let run1 finish -> run2 must start
    await run1.task
    await run2.task
    assert run1.status == RunStatus.COMPLETED
    assert run2.status == RunStatus.COMPLETED


@pytest.mark.asyncio
async def test_cancel_queued_run(manager, stores, monkeypatch):
    projects, _ = stores
    projects.create("q3", "Q3")
    projects.create("q4", "Q4")

    import threading

    from restudio.providers.x2t.mock import MockX2T

    gate = threading.Event()

    def gated_transcribe(self, input_path, source_kind, params, on_progress, workdir=None):
        gate.wait(timeout=5)
        from restudio.contracts.segment import Transcript

        return Transcript(source_kind=source_kind, segments=[])

    monkeypatch.setattr(MockX2T, "transcribe", gated_transcribe)

    run1 = manager.start(make_config("q3", pause=False))
    run2 = manager.start(make_config("q4", pause=False))
    await asyncio.sleep(0.05)
    assert run2.status == RunStatus.QUEUED

    assert manager.cancel(run2.run_id)
    assert run2.status == RunStatus.CANCELLED

    gate.set()
    await run1.task
    assert run1.status == RunStatus.COMPLETED
    await asyncio.sleep(0.05)
    # The cancelled run must NOT have been started after the slot freed.
    assert run2.status == RunStatus.CANCELLED
    assert run2.task is None


@pytest.mark.asyncio
async def test_queued_run_rejected_for_same_project(manager, stores, monkeypatch):
    projects, _ = stores
    projects.create("q5", "Q5")

    import threading

    from restudio.providers.x2t.mock import MockX2T

    gate = threading.Event()

    def gated_transcribe(self, input_path, source_kind, params, on_progress, workdir=None):
        gate.wait(timeout=5)
        from restudio.contracts.segment import Transcript

        return Transcript(source_kind=source_kind, segments=[])

    monkeypatch.setattr(MockX2T, "transcribe", gated_transcribe)
    try:
        run1 = manager.start(make_config("q5", pause=False))
        await asyncio.sleep(0.05)
        with pytest.raises(RuntimeError, match="already has an active run"):
            manager.start(make_config("q5", pause=False))
    finally:
        gate.set()
        await run1.task
