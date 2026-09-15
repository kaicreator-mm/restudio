"""Progress events streamed to the UI (over WebSocket) during a pipeline run."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Stage(str, Enum):
    X2T = "x2t"
    T2T = "t2t"
    T2X = "t2x"


class EventType(str, Enum):
    STAGE_START = "stage_start"
    PROGRESS = "progress"
    STAGE_DONE = "stage_done"
    PAUSED = "paused"          # pipeline halted for human-in-the-loop review
    REVIEW_REQUIRED = "review_required"  # a t2t node asked for confirmation (e.g. glossary)
    OUTPUT_READY = "output_ready"  # one t2x artifact finished
    DONE = "done"             # whole pipeline finished
    ERROR = "error"
    CANCELLED = "cancelled"   # run was cancelled by the user (B3)


class ProgressEvent(BaseModel):
    type: EventType
    stage: Stage | None = None
    node_id: str | None = None      # t2t node id or t2x format
    message: str = ""
    fraction: float = 0.0           # 0..1 within the current unit of work
    data: dict[str, Any] = Field(default_factory=dict)  # e.g. {"artifact": "/path/blog.md"}
