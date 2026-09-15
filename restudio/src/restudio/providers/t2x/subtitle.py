"""Subtitle T2X provider — FUNCTIONAL. Builds an .srt from timed segments.

Requires transcript.is_timed (needs timestamps). If the segments carry the original
source text in meta['source_text'] (the translate node can stash it), this emits a
BILINGUAL srt (source line + target line); otherwise a single-language srt.

This is a good first real output to verify end-to-end before TTS/video work.
TODO(claude, optional): ASS with word-level karaoke highlight (F3.x) — needs word
timestamps from X2T carried through.
"""

from __future__ import annotations

import os
from typing import ClassVar

from restudio.contracts.segment import Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn
from restudio.providers.t2x import _ass


class SubtitleT2X:
    provider_id: ClassVar[str] = "subtitle"
    output_format: ClassVar[str] = "bilingual_srt"

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        return [
            ParamSpec(name="bilingual", type="bool", default=True, label="Bilingual (source+target)"),
            ParamSpec(name="max_chars_per_line", type="int", default=0,
                      label="Max chars per line (0 = no wrapping)"),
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
            raise ValueError("subtitle output requires a time-based source (timestamps).")
        bilingual = bool(params.get("bilingual", True))
        variant = params.get("target_lang") or params.get("variant")
        max_chars = int(params.get("max_chars_per_line", 0) or 0)
        max_cps = float(params.get("max_cps", 0) or 0)

        # D4: reading-rate diagnostics (meta["cps_overflow"] on offenders).
        flagged = _ass.flag_cps_overflows(transcript.segments, max_cps, variant)

        path = os.path.join(workdir, "subtitles.srt")
        n = len(transcript.segments)
        with open(path, "w", encoding="utf-8") as f:
            for i, s in enumerate(transcript.segments, start=1):
                if s.start_ms is None or s.end_ms is None:
                    continue
                f.write(f"{i}\n{_ts(s.start_ms)} --> {_ts(s.end_ms)}\n")
                text = _ass.wrap_text(s.variant_text(variant), max_chars)
                src = s.meta.get("source_text")
                if bilingual and src:
                    src_line = _ass.wrap_text(str(src), max_chars)
                    f.write(src_line + "\n" + text + "\n\n")
                else:
                    f.write(text + "\n\n")
                on_progress(f"subtitle: {i}/{n}", i / max(n, 1))

        if flagged:
            on_progress(
                f"WARNING: {flagged} segment(s) exceed max_cps={max_cps} "
                "(see meta['cps_overflow']); consider re-translating shorter.",
                1.0,
            )
        return path


def _ts(ms: int) -> str:
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
