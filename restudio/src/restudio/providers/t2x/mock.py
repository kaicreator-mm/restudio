"""Mock T2X — writes a small text artifact so the parallel fan-out runs in tests."""

from __future__ import annotations

import os
from typing import ClassVar

from restudio.contracts.segment import Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn


class MockT2X:
    provider_id: ClassVar[str] = "mock"
    output_format: ClassVar[str] = "mock_txt"

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        return []

    def generate(
        self,
        transcript: Transcript,
        source_media: str | None,
        prompt: str | None,
        params: dict,
        workdir: str,
        on_progress: ProgressFn,
    ) -> str:
        on_progress("mock t2x: writing", 0.5)
        path = os.path.join(workdir, "mock_output.txt")
        with open(path, "w", encoding="utf-8") as f:
            for s in transcript.segments:
                f.write(s.text + "\n")
        on_progress("mock t2x: done", 1.0)
        return path
