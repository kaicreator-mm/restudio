"""RunManager — registry of pipeline runs: queue, cancellation, reconnect (B3+D1).

The Orchestrator stays the engine. RunManager adds the run lifecycle around it:

- runs execute as asyncio tasks DECOUPLED from any WebSocket — a client
  disconnecting does not stop the run;
- every run keeps its event log so a later subscriber can REPLAY it (attach);
- BATCH QUEUE (D1): runs start FIFO and only ONE runs executes at a time —
  long media jobs fight for the same CPU/GPU, so we serialize them instead of
  letting N projects thrash the machine;
- one active/queued run per project (concurrent starts are rejected);
- cooperative cancellation via a ``threading.Event`` that the orchestrator
  checks at stage / T2T-node boundaries (see Orchestrator.run(cancel_event=...)).

A paused run's coroutine has already returned — "resume" is always a NEW run
(start with ``resume_past_pause``); ``attach`` on a paused run just replays its
log so a reconnecting client sees where things stand.

The registry and queue are in-memory; persistence of either is V1.
"""

from __future__ import annotations

import asyncio
import itertools
import logging
import threading
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import AsyncIterator

from restudio.contracts.pipeline import PipelineConfig
from restudio.pipeline.events import EventType, ProgressEvent, Stage

logger = logging.getLogger(__name__)


class RunCancelled(Exception):
    """Raised inside the pipeline when the run's cancel event is set."""


class RunStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


#: Events that end a subscriber's stream for one run. PAUSED / REVIEW_REQUIRED
#: end the stream too: the run's coroutine has returned; resuming is a new run.
_STREAM_END = {
    EventType.DONE,
    EventType.ERROR,
    EventType.CANCELLED,
    EventType.PAUSED,
    EventType.REVIEW_REQUIRED,
}

#: Statuses for which attach() still returns the run.
_ACTIVE = {RunStatus.RUNNING, RunStatus.PAUSED}

#: Statuses that occupy the single execution slot.
_BUSY = {RunStatus.RUNNING}

#: Statuses that block a second start for the same project.
_OCCUPIED = {RunStatus.RUNNING, RunStatus.QUEUED}


@dataclass
class Run:
    run_id: str
    project_id: str
    status: RunStatus = RunStatus.QUEUED
    log: list[ProgressEvent] = field(default_factory=list)
    cancel_event: threading.Event = field(default_factory=threading.Event)
    task: asyncio.Task | None = None
    _subscribers: set = field(default_factory=set, repr=False)

    def _push(self, ev: ProgressEvent) -> None:
        self.log.append(ev)
        for q in list(self._subscribers):
            q.put_nowait(ev)


class RunManager:
    def __init__(self, orchestrator):
        # Duck-typed on purpose: needs ``run(config, emit, *, start_stage=...,
        # resume_past_pause=..., cancel_event=...)``. Not importing Orchestrator
        # here avoids a circular import (orchestrator imports RunCancelled).
        self.orchestrator = orchestrator
        self._runs: dict[str, Run] = {}
        self._launchers: dict[str, object] = {}  # run_id -> zero-arg launcher
        self._queue: deque[str] = deque()
        self._counter = itertools.count(1)

    # --- lifecycle -----------------------------------------------------------

    def start(
        self,
        config: PipelineConfig,
        *,
        start_stage: Stage | None = None,
        resume_past_pause: bool = False,
    ) -> Run:
        for r in self._runs.values():
            if r.project_id == config.project_id and r.status in _OCCUPIED:
                raise RuntimeError(
                    f"Project '{config.project_id}' already has an active run "
                    f"({r.run_id}). Cancel it or wait for it to finish."
                )

        run = Run(run_id=f"run_{next(self._counter)}", project_id=config.project_id)
        self._runs[run.run_id] = run

        def _launch() -> None:
            run.status = RunStatus.RUNNING
            run._push(ProgressEvent(
                type=EventType.PROGRESS, message=f"Run started ({run.run_id}).",
            ))

            async def _emit(ev: ProgressEvent) -> None:
                if ev.type in (EventType.PAUSED, EventType.REVIEW_REQUIRED):
                    run.status = RunStatus.PAUSED
                run._push(ev)

            async def _body() -> None:
                try:
                    await self.orchestrator.run(
                        config,
                        _emit,
                        start_stage=start_stage,
                        resume_past_pause=resume_past_pause,
                        cancel_event=run.cancel_event,
                    )
                    if run.status == RunStatus.RUNNING:
                        run.status = RunStatus.COMPLETED
                except RunCancelled:
                    run.status = RunStatus.CANCELLED
                except Exception as exc:
                    logger.exception("run %s failed", run.run_id)
                    run.status = RunStatus.FAILED
                    # The orchestrator usually emitted the ERROR itself; don't duplicate.
                    if not (run.log and run.log[-1].type == EventType.ERROR):
                        run._push(ProgressEvent(type=EventType.ERROR, message=str(exc)))
                finally:
                    self._pump()  # free the slot for the next queued run

            run.task = asyncio.get_running_loop().create_task(_body())

        self._launchers[run.run_id] = _launch
        self._queue.append(run.run_id)
        self._pump()
        self._gc()
        return run

    def _pump(self) -> None:
        """Start the next queued run if the execution slot is free."""
        if any(r.status in _BUSY for r in self._runs.values()):
            return
        while self._queue:
            run_id = self._queue.popleft()
            run = self._runs.get(run_id)
            launch = self._launchers.pop(run_id, None)
            if run is None or run.status != RunStatus.QUEUED or launch is None:
                continue  # cancelled while waiting
            launch()
            return

    def attach(self, project_id: str) -> Run | None:
        """Most recent still-relevant run (running or paused) for a project.

        A completed run supersedes any earlier paused run of the same project
        (the pause point has been passed); a failed/cancelled one does not —
        the paused run is still the point to resume from.
        """
        best: Run | None = None
        for r in self._runs.values():  # dict preserves start order
            if r.project_id != project_id:
                continue
            if r.status in _ACTIVE:
                best = r
            elif r.status == RunStatus.COMPLETED:
                best = None
        return best

    def get(self, run_id: str) -> Run | None:
        return self._runs.get(run_id)

    def cancel(self, run_id: str) -> bool:
        """Request cancellation. Returns False if the run is unknown or finished."""
        run = self._runs.get(run_id)
        if run is None:
            return False
        if run.status == RunStatus.QUEUED:
            # Still waiting in line — drop it outright (pump skips it).
            run.status = RunStatus.CANCELLED
            run._push(ProgressEvent(type=EventType.CANCELLED, message="Run cancelled."))
            self._pump()
            return True
        if run.status not in _ACTIVE:
            return False
        if run.status == RunStatus.PAUSED:
            # Its coroutine already returned; mark it cancelled directly.
            run.status = RunStatus.CANCELLED
            run._push(ProgressEvent(type=EventType.CANCELLED, message="Run cancelled."))
            return True
        run.cancel_event.set()  # orchestrator observes this at the next boundary
        return True

    def cancel_project(self, project_id: str) -> bool:
        run = self.attach(project_id)
        if run is None:
            # A queued run is not attachable but still cancellable.
            run = next(
                (r for r in self._runs.values()
                 if r.project_id == project_id and r.status == RunStatus.QUEUED),
                None,
            )
        return self.cancel(run.run_id) if run else False

    def list_runs(self) -> list[dict]:
        """Newest first, for the UI's queue/runs view."""
        return [self._run_dict(r) for r in reversed(list(self._runs.values()))]

    def queue_state(self) -> dict:
        """The batch queue for the UI (D1): the active run + waiting runs."""
        active = next((r for r in self._runs.values() if r.status in _BUSY), None)
        queued = [
            self._runs[rid] for rid in self._queue
            if rid in self._runs and self._runs[rid].status == RunStatus.QUEUED
        ]
        return {
            "active": self._run_dict(active) if active else None,
            "queued": [self._run_dict(r) for r in queued],
        }

    @staticmethod
    def _run_dict(r: Run) -> dict:
        return {"run_id": r.run_id, "project_id": r.project_id, "status": r.status.value}

    # --- streaming -----------------------------------------------------------

    async def events(self, run: Run) -> AsyncIterator[ProgressEvent]:
        """Replay the run's log, then live events, until the stream ends.

        Replay + subscribe happen with no await in between, so within the event
        loop they are atomic: no event is missed or seen twice.
        """
        q: asyncio.Queue = asyncio.Queue()
        for ev in run.log:
            q.put_nowait(ev)
        run._subscribers.add(q)
        try:
            while True:
                ev = await q.get()
                yield ev
                if ev.type in _STREAM_END:
                    return
                # Belt-and-braces for terminal states that emitted no end event.
                if run.status not in _ACTIVE and run.status != RunStatus.QUEUED and q.empty():
                    return
        finally:
            run._subscribers.discard(q)

    # --- housekeeping ----------------------------------------------------------

    def _gc(self) -> None:
        """Keep the registry bounded: drop oldest terminal runs beyond 200."""
        if len(self._runs) <= 200:
            return
        for run_id, r in list(self._runs.items()):
            if len(self._runs) <= 200:
                break
            if r.status not in _ACTIVE and r.status not in _BUSY and r.status != RunStatus.QUEUED:
                del self._runs[run_id]
