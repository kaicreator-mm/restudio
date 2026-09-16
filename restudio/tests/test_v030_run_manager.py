from __future__ import annotations

import pytest

from restudio.pipeline.events import EventType, ProgressEvent, Stage
from restudio.pipeline.run_manager import RunManager, RunStatus
from tests.conftest import make_config


class _PartialOutputOrchestrator:
    async def run(self, config, emit, **_kwargs):
        await emit(
            ProgressEvent(
                type=EventType.ERROR,
                stage=Stage.T2X,
                node_id="dubbed_video",
                message="renderer failed",
            )
        )
        await emit(
            ProgressEvent(
                type=EventType.OUTPUT_READY,
                stage=Stage.T2X,
                node_id="subtitle",
                data={"artifact": "/tmp/subtitle.srt"},
            )
        )
        await emit(
            ProgressEvent(
                type=EventType.DONE,
                message="Pipeline finished with failed outputs: dubbed_video",
                data={
                    "succeeded_outputs": ["subtitle"],
                    "failed_outputs": ["dubbed_video"],
                },
            )
        )


class _FatalOrchestrator:
    async def run(self, config, emit, **_kwargs):
        await emit(ProgressEvent(type=EventType.ERROR, message="fatal pipeline error"))


class _PauseThenPartialOrchestrator:
    def __init__(self):
        self.calls = 0

    async def run(self, config, emit, **_kwargs):
        self.calls += 1
        if self.calls == 1:
            await emit(
                ProgressEvent(
                    type=EventType.PAUSED,
                    stage=Stage.X2T,
                    message="review source",
                )
            )
            return
        await emit(
            ProgressEvent(
                type=EventType.DONE,
                message="partial production complete",
                data={
                    "succeeded_outputs": ["subtitle"],
                    "failed_outputs": ["dubbed_video"],
                },
            )
        )


@pytest.mark.asyncio
async def test_recoverable_t2x_error_does_not_end_stream_early():
    manager = RunManager(_PartialOutputOrchestrator())
    run = manager.start(make_config("partial_stream", pause=False))

    events = [event async for event in manager.events(run)]
    await run.task

    assert [event.type for event in events][-3:] == [
        EventType.ERROR,
        EventType.OUTPUT_READY,
        EventType.DONE,
    ]
    assert run.status == RunStatus.PARTIALLY_COMPLETED
    assert manager.list_runs()[0]["status"] == "partially_completed"


@pytest.mark.asyncio
async def test_partial_terminal_run_supersedes_older_pause_for_attach():
    orchestrator = _PauseThenPartialOrchestrator()
    manager = RunManager(orchestrator)
    config = make_config("partial_after_pause", pause=False)

    paused = manager.start(config)
    await paused.task
    assert paused.status == RunStatus.PAUSED
    assert manager.attach(config.project_id) is paused

    partial = manager.start(config, resume_past_pause=True)
    await partial.task
    assert partial.status == RunStatus.PARTIALLY_COMPLETED
    assert manager.attach(config.project_id) is None


@pytest.mark.asyncio
async def test_fatal_error_marks_run_failed_and_ends_stream():
    manager = RunManager(_FatalOrchestrator())
    run = manager.start(make_config("fatal_stream", pause=False))

    events = [event async for event in manager.events(run)]
    await run.task

    assert events[-1].type == EventType.ERROR
    assert events[-1].stage is None
    assert run.status == RunStatus.FAILED
