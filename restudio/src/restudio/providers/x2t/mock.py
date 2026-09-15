"""Mock X2T — returns canned timed segments so the spine runs with zero heavy deps.

Keep this working forever: it is how tests and `make smoke` exercise the full
pipeline without faster-whisper/Demucs installed. Real providers replace it at run
time via config (`provider: faster_whisper`), never by deleting this.
"""

from __future__ import annotations

from typing import ClassVar

from restudio.contracts.segment import Segment, SourceKind, Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn


class MockX2T:
    provider_id: ClassVar[str] = "mock"

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        return [
            ParamSpec(name="separate_bgm", type="bool", default=False, label="Separate background"),
            ParamSpec(name="diarization", type="bool", default=False, label="Speaker diarization"),
            ParamSpec(name="vad_silence_protect", type="bool", default=True, label="Protect silences"),
        ]

    def transcribe(
        self,
        input_path: str,
        source_kind: SourceKind,
        params: dict,
        on_progress: ProgressFn,
        workdir: str | None = None,
    ) -> Transcript:
        on_progress("mock x2t: producing canned transcript", 0.5)
        timed = source_kind.is_time_based
        lines = [
            "Apple Silicon changed the laptop market overnight.",
            "Look at this benchmark.",  # an intentional pause would follow in real media
            "The performance per watt is simply unmatched.",
        ]
        segs: list[Segment] = []
        for i, text in enumerate(lines):
            segs.append(
                Segment(
                    id=f"seg_{i:04d}",
                    text=text,
                    start_ms=(i * 3000) if timed else None,
                    end_ms=(i * 3000 + 2500) if timed else None,
                    speaker_id="spk_A" if (timed and params.get("diarization")) else None,
                )
            )
        on_progress("mock x2t: done", 1.0)
        return Transcript(source_kind=source_kind, segments=segs)
