"""Shared subtitle helpers for T2X outputs (ASS + SRT)."""

from __future__ import annotations

import os
from pathlib import Path

from restudio.contracts.segment import Segment, Transcript

DEFAULT_HEADER = """[Script Info]
Title: restudio
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default, {font}, 48, &H0000FFFF, &H00FFFFFF, &H00000000, &H00000000, 0, 0, 0, 0, 100, 100, 0, 0, 1, 2, 0, 2, 10, 10, 60, 1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

#: Fonts that actually cover these scripts on common systems. Arial renders
#: Burmese/Thai as tofu boxes, so pick a script-covering font when we can.
_SCRIPT_FONTS = {
    "my": "Myanmar Text",
    "th": "Leelawadee UI",
    "km": "Khmer UI",
    "lo": "Lao UI",
}


def default_font_for(lang: str | None) -> str:
    """Pick a font that covers the target language's script (fallback: Arial)."""
    if lang:
        key = lang.split("-")[0].lower()
        if key in _SCRIPT_FONTS:
            return _SCRIPT_FONTS[key]
    return "Arial"


def ms_to_ass(ms: int) -> str:
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    cs = ms // 10
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def wrap_text(text: str, max_chars_per_line: int) -> str:
    """Greedy-wrap text into lines of at most ``max_chars_per_line`` characters.

    Wraps at whitespace boundaries; a token longer than the limit is hard-split
    (CJK runs have no spaces, so they are split by length). ``max_chars_per_line
    <= 0`` disables wrapping. Lines are joined with ``\n``.
    """
    if max_chars_per_line <= 0:
        return text
    text = text.replace("\n", " ").strip()
    if len(text) <= max_chars_per_line:
        return text

    lines: list[str] = []
    cur = ""
    for token in text.split():
        # Hard-split oversized tokens (e.g. a CJK run with no spaces).
        while len(token) > max_chars_per_line:
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(token[:max_chars_per_line])
            token = token[max_chars_per_line:]
        if not token:
            continue
        if cur and len(cur) + 1 + len(token) > max_chars_per_line:
            lines.append(cur)
            cur = token
        else:
            cur = f"{cur} {token}" if cur else token
    if cur:
        lines.append(cur)
    return "\n".join(lines)


def flag_cps_overflows(
    segments: list[Segment], max_cps: float, variant: str | None = None
) -> int:
    """Flag segments whose reading rate exceeds ``max_cps`` (chars per second).

    Sets ``meta["cps_overflow"] = {"cps": ..., "max_cps": ...}`` on offenders and
    returns how many were flagged. ``max_cps <= 0`` disables the check.
    Diagnostics only — never alters text or timing (D4).
    """
    if max_cps is None or max_cps <= 0:
        return 0
    flagged = 0
    for seg in segments:
        if seg.start_ms is None or seg.end_ms is None:
            continue
        dur_s = (seg.end_ms - seg.start_ms) / 1000
        if dur_s <= 0:
            continue
        cps = len(seg.variant_text(variant)) / dur_s
        if cps > max_cps:
            seg.meta["cps_overflow"] = {"cps": round(cps, 2), "max_cps": float(max_cps)}
            flagged += 1
    return flagged


def karaoke_text(
    words: list[tuple[int, int, str]],
    seg_start: int,
    seg_end: int,
    target_text: str,
) -> str:
    """Build an ASS karaoke tag sequence for target_text using source word timings.

    If the target text has a different number of tokens than the source word
    timestamps, the available timings are distributed sequentially; any mismatch
    is handled gracefully so the subtitle still renders.
    """
    tokens = [t for t in target_text.split() if t]
    if not tokens:
        return target_text

    parts: list[str] = []
    prev_end = seg_start

    n = min(len(tokens), len(words))
    for i in range(n):
        start, end, _ = words[i]
        gap_cs = max(0, (start - prev_end) // 10)
        dur_cs = max(1, (end - start) // 10)
        if gap_cs:
            parts.append(f"{{\\k{gap_cs}}}")
        parts.append(f"{{\\k{dur_cs}}}{tokens[i]}")
        prev_end = end

    leftover = tokens[n:]
    if leftover:
        remaining_ms = max(10, seg_end - prev_end)
        per_token = max(1, remaining_ms // max(len(leftover), 1) // 10)
        for token in leftover:
            parts.append(f"{{\\k{per_token}}}{token}")
        prev_end = seg_end

    trail_cs = max(0, (seg_end - prev_end) // 10)
    if trail_cs:
        parts.append(f"{{\\k{trail_cs}}}")

    return "".join(parts)


def build_ass_dialogue(
    seg: Segment,
    variant: str | None = None,
    *,
    bilingual: bool = False,
    karaoke: bool = False,
    max_chars_per_line: int = 0,
) -> str | None:
    """Build one ASS Dialogue line for a segment.

    If karaoke is enabled and word-level timestamps are present, the target text
    is rendered with per-word highlight tags (line wrapping does NOT apply to
    karaoke-tagged lines — splitting the tag sequence would break highlighting).
    Plain lines are wrapped to ``max_chars_per_line`` when set (>0).
    """
    if seg.start_ms is None or seg.end_ms is None:
        return None

    start = ms_to_ass(seg.start_ms)
    end = ms_to_ass(seg.end_ms)
    raw_text = seg.variant_text(variant)
    text = wrap_text(raw_text, max_chars_per_line).replace("\n", "\\N")
    src = seg.meta.get("source_text", "")

    display_parts: list[str] = []
    if bilingual and src:
        src_line = wrap_text(str(src), max_chars_per_line).replace("\n", "\\N")
        display_parts.append(src_line)

    if karaoke:
        words = seg.meta.get("word_timestamps", [])
        if words:
            # Karaoke tags are positional: feed the RAW text, never the wrapped one.
            display_parts.append(karaoke_text(words, seg.start_ms, seg.end_ms, raw_text))
        else:
            display_parts.append(text)
    else:
        display_parts.append(text)

    display = "\\N".join(display_parts)
    return f"Dialogue: 0,{start},{end},Default,,0,0,0,,{display}"


def build_ass_file(
    transcript: Transcript,
    workdir: str,
    *,
    variant: str | None = None,
    bilingual: bool = False,
    karaoke: bool = False,
    filename: str = "subtitles.ass",
    font: str | None = None,
    max_chars_per_line: int = 0,
) -> str:
    """Write a complete ASS file and return its path.

    ``font`` overrides the Style fontname; when omitted, a script-covering font
    is chosen from the variant language (Burmese/Thai/... would otherwise render
    as tofu boxes with Arial). ``max_chars_per_line > 0`` wraps plain lines (D4).
    """
    ass_path = os.path.join(workdir, filename)
    header = DEFAULT_HEADER.replace("{font}", font or default_font_for(variant))
    lines = [header]
    for seg in transcript.segments:
        dialogue = build_ass_dialogue(
            seg,
            variant=variant,
            bilingual=bilingual,
            karaoke=karaoke,
            max_chars_per_line=max_chars_per_line,
        )
        if dialogue:
            lines.append(dialogue)
    Path(ass_path).write_text("\n".join(lines), encoding="utf-8")
    return ass_path
