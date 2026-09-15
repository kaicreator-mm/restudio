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
            )
        )


class _FatalOrchestrator:
    async def run(self, config, emit, **_kwargs):
        await emit(ProgressEvent(type=EventType.ERROR, message="fatal pipeline error"))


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
    assert run.status == RunStatus.COMPLETED


@pytest.mark.asyncio
async def test_fatal_error_marks_run_failed_and_ends_stream():
    manager = RunManager(_FatalOrchestrator())
    run = manager.start(make_config("fatal_stream", pause=False))

    events = [event async for event in manager.events(run)]
    await run.task

    assert events[-1].type == EventType.ERROR
    assert events[-1].stage is None
    assert run.status == RunStatus.FAILED
