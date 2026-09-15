"""ASS word-level karaoke subtitle T2X output.

Requires transcript.is_timed and word-level timestamps in
Segment.meta['word_timestamps'] (carried from faster-whisper). Falls back to
plain highlighted text if word timestamps are absent.
"""

from __future__ import annotations

from typing import ClassVar

from restudio.contracts.segment import Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn
from restudio.providers.t2x import _ass


class AssKaraokeT2X:
    provider_id: ClassVar[str] = "ass_karaoke"
    output_format: ClassVar[str] = "ass_karaoke"

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        return [
            ParamSpec(name="bilingual", type="bool", default=True, label="Bilingual (source+target)"),
            ParamSpec(name="karaoke", type="bool", default=True, label="Word-level karaoke highlight"),
            ParamSpec(name="max_chars_per_line", type="int", default=0,
                      label="Max chars per line (0 = no wrapping; karaoke lines exempt)"),
            ParamSpec(name="max_cps", type="float", default=0,
                      label="Max chars/second reading rate (0 = no check)"),
        ]

    def generate(
        self,
        transcript: Transcript,
        source_media: str | None,
        prompt: str | None,
        params: dict,
        workdir: str,
        on_progress: ProgressFn,
    ) -> str:
        if not transcript.is_timed:
            raise ValueError("ass_karaoke requires a time-based source (timestamps).")

        bilingual = bool(params.get("bilingual", True))
        karaoke = bool(params.get("karaoke", True))
        variant = params.get("target_lang") or params.get("variant")
        max_chars = int(params.get("max_chars_per_line", 0) or 0)
        max_cps = float(params.get("max_cps", 0) or 0)

        flagged = _ass.flag_cps_overflows(transcript.segments, max_cps, variant)

        path = _ass.build_ass_file(
            transcript,
            workdir,
            variant=variant,
            bilingual=bilingual,
            karaoke=karaoke,
            filename="karaoke.ass",
            max_chars_per_line=max_chars,
        )

        if flagged:
            on_progress(
                f"WARNING: {flagged} segment(s) exceed max_cps={max_cps} "
                "(see meta['cps_overflow'])",
                1.0,
            )
        on_progress("ass karaoke: done", 1.0)
        return path
