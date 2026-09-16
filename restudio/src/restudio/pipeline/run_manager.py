"""RunManager — registry of pipeline runs: queue, cancellation and reconnect.

The Orchestrator remains the execution engine. RunManager owns lifecycle around
it: a run survives WebSocket disconnects, progress can be replayed, and one
local heavy-media run executes at a time.

v0.3 distinguishes a recoverable T2X sibling failure from a fatal run error.
One output may fail while other independent outputs continue; subscribers must
therefore keep streaming until the final run-level event arrives.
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
    PARTIALLY_COMPLETED = "partially_completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


_STREAM_END = {
    EventType.DONE,
    EventType.ERROR,
    EventType.CANCELLED,
    EventType.PAUSED,
    EventType.REVIEW_REQUIRED,
}

_ACTIVE = {RunStatus.RUNNING, RunStatus.PAUSED}
_BUSY = {RunStatus.RUNNING}
_OCCUPIED = {RunStatus.RUNNING, RunStatus.QUEUED}
_SUCCESS_TERMINAL = {RunStatus.COMPLETED, RunStatus.PARTIALLY_COMPLETED}


def _is_recoverable_output_error(event: ProgressEvent) -> bool:
    """A named T2X sibling error is evidence, not a fatal run boundary."""
    return (
        event.type == EventType.ERROR
        and event.stage == Stage.T2X
        and event.node_id is not None
    )


def _is_stream_end(event: ProgressEvent) -> bool:
    return event.type in _STREAM_END and not _is_recoverable_output_error(event)


def _done_status(event: ProgressEvent) -> RunStatus:
    failed_outputs = event.data.get("failed_outputs")
    if isinstance(failed_outputs, list) and failed_outputs:
        return RunStatus.PARTIALLY_COMPLETED
    return RunStatus.COMPLETED


@dataclass
class Run:
    run_id: str
    project_id: str
    status: RunStatus = RunStatus.QUEUED
    log: list[ProgressEvent] = field(default_factory=list)
    cancel_event: threading.Event = field(default_factory=threading.Event)
    task: asyncio.Task | None = None
    _subscribers: set = field(default_factory=set, repr=False)

    def _push(self, event: ProgressEvent) -> None:
        self.log.append(event)
        for queue in list(self._subscribers):
            queue.put_nowait(event)


class RunManager:
    def __init__(self, orchestrator):
        # Duck-typed on purpose: needs ``run(config, emit, *, start_stage=...,
        # resume_past_pause=..., cancel_event=...)``. Avoid importing Orchestrator
        # here because orchestrator imports RunCancelled.
        self.orchestrator = orchestrator
        self._runs: dict[str, Run] = {}
        self._launchers: dict[str, object] = {}
        self._queue: deque[str] = deque()
        self._counter = itertools.count(1)

    def start(
        self,
        config: PipelineConfig,
        *,
        start_stage: Stage | None = None,
        resume_past_pause: bool = False,
    ) -> Run:
        for existing in self._runs.values():
            if existing.project_id == config.project_id and existing.status in _OCCUPIED:
                raise RuntimeError(
                    f"Project '{config.project_id}' already has an active run "
                    f"({existing.run_id}). Cancel it or wait for it to finish."
                )

        run = Run(run_id=f"run_{next(self._counter)}", project_id=config.project_id)
        self._runs[run.run_id] = run

        def _launch() -> None:
            run.status = RunStatus.RUNNING
            run._push(
                ProgressEvent(
                    type=EventType.PROGRESS,
                    message=f"Run started ({run.run_id}).",
                )
            )

            async def _emit(event: ProgressEvent) -> None:
                if event.type in (EventType.PAUSED, EventType.REVIEW_REQUIRED):
                    run.status = RunStatus.PAUSED
                elif event.type == EventType.CANCELLED:
                    run.status = RunStatus.CANCELLED
                elif event.type == EventType.DONE:
                    run.status = _done_status(event)
                elif event.type == EventType.ERROR and not _is_recoverable_output_error(event):
                    run.status = RunStatus.FAILED
                run._push(event)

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
                    if not (run.log and run.log[-1].type == EventType.ERROR):
                        run._push(ProgressEvent(type=EventType.ERROR, message=str(exc)))
                finally:
                    self._pump()

            run.task = asyncio.get_running_loop().create_task(_body())

        self._launchers[run.run_id] = _launch
        self._queue.append(run.run_id)
        self._pump()
        self._gc()
        return run

    def _pump(self) -> None:
        """Start the next queued run if the execution slot is free."""
        if any(run.status in _BUSY for run in self._runs.values()):
            return
        while self._queue:
            run_id = self._queue.popleft()
            run = self._runs.get(run_id)
            launch = self._launchers.pop(run_id, None)
            if run is None or run.status != RunStatus.QUEUED or launch is None:
                continue
            launch()
            return

    def attach(self, project_id: str) -> Run | None:
        """Return the most recent still-relevant running or paused run."""
        best: Run | None = None
        for run in self._runs.values():
            if run.project_id != project_id:
                continue
            if run.status in _ACTIVE:
                best = run
            elif run.status in _SUCCESS_TERMINAL:
                best = None
        return best

    def get(self, run_id: str) -> Run | None:
        return self._runs.get(run_id)

    def cancel(self, run_id: str) -> bool:
        """Request cancellation. Returns False if the run is unknown or terminal."""
        run = self._runs.get(run_id)
        if run is None:
            return False
        if run.status == RunStatus.QUEUED:
            run.status = RunStatus.CANCELLED
            run._push(ProgressEvent(type=EventType.CANCELLED, message="Run cancelled."))
            self._pump()
            return True
        if run.status not in _ACTIVE:
            return False
        if run.status == RunStatus.PAUSED:
            run.status = RunStatus.CANCELLED
            run._push(ProgressEvent(type=EventType.CANCELLED, message="Run cancelled."))
            return True
        run.cancel_event.set()
        return True

    def cancel_project(self, project_id: str) -> bool:
        run = self.attach(project_id)
        if run is None:
            run = next(
                (
                    candidate
                    for candidate in self._runs.values()
                    if candidate.project_id == project_id and candidate.status == RunStatus.QUEUED
                ),
                None,
            )
        return self.cancel(run.run_id) if run else False

    def list_runs(self) -> list[dict]:
        """Newest first, for the UI's queue/runs view."""
        return [self._run_dict(run) for run in reversed(list(self._runs.values()))]

    def queue_state(self) -> dict:
        """The local batch queue: one active heavy run plus waiting runs."""
        active = next((run for run in self._runs.values() if run.status in _BUSY), None)
        queued = [
            self._runs[run_id]
            for run_id in self._queue
            if run_id in self._runs and self._runs[run_id].status == RunStatus.QUEUED
        ]
        return {
            "active": self._run_dict(active) if active else None,
            "queued": [self._run_dict(run) for run in queued],
        }

    @staticmethod
    def _run_dict(run: Run) -> dict:
        return {"run_id": run.run_id, "project_id": run.project_id, "status": run.status.value}

    async def events(self, run: Run) -> AsyncIterator[ProgressEvent]:
        """Replay the run log, then stream live events until a run-level boundary."""
        queue: asyncio.Queue = asyncio.Queue()
        for event in run.log:
            queue.put_nowait(event)
        run._subscribers.add(queue)
        try:
            while True:
                event = await queue.get()
                yield event
                if _is_stream_end(event):
                    return
                if run.status not in _ACTIVE and run.status != RunStatus.QUEUED and queue.empty():
                    return
        finally:
            run._subscribers.discard(queue)

    def _gc(self) -> None:
        """Keep the registry bounded: drop oldest terminal runs beyond 200."""
        if len(self._runs) <= 200:
            return
        for run_id, run in list(self._runs.items()):
            if len(self._runs) <= 200:
                break
            if run.status not in _ACTIVE and run.status not in _BUSY and run.status != RunStatus.QUEUED:
                del self._runs[run_id]
