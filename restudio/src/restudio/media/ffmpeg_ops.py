"""FFmpeg operations — ONLY the loop-essential ones (see PRD F10).

Included (closed-loop necessary): extract_audio, mix, burn_subtitles, compose.
NOT included (and must not creep in just because ffmpeg can do them): transitions,
color grading, watermarks, PiP, format zoo, freeze-frame retiming. Those are V1+.

These shell out to the `ffmpeg` binary (a system dependency, documented in README).
"""

from __future__ import annotations

import shutil
import subprocess


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg not found on PATH. Install it (see README).")
    return exe


def _ffprobe() -> str:
    exe = shutil.which("ffprobe")
    if not exe:
        raise RuntimeError("ffprobe not found on PATH. It ships with ffmpeg (see README).")
    return exe


def _run(args: list[str]) -> None:
    subprocess.run([_ffmpeg(), "-y", "-loglevel", "error", *args], check=True)


def probe_duration_ms(path: str) -> int:
    """Media duration in ms via ffprobe (NOT ffmpeg — -show_entries is ffprobe-only)."""
    out = subprocess.run(
        [
            _ffprobe(),
            "-v", "quiet",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            path,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return int(float(out.stdout.strip()) * 1000)


def extract_audio(video_path: str, out_wav: str, sr: int = 16000) -> str:
    """Extract mono PCM wav (X2T input)."""
    _run(["-i", video_path, "-vn", "-ac", "1", "-ar", str(sr), out_wav])
    return out_wav


def mix(vocal_wav: str, background_wav: str, out_wav: str) -> str:
    """Re-mix dubbed vocals with the LOCKED background track (BGM preservation)."""
    _run([
        "-i", vocal_wav, "-i", background_wav,
        "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=longest:normalize=0[a]",
        "-map", "[a]", out_wav,
    ])
    return out_wav


def burn_subtitles(video_path: str, ass_or_srt: str, out_path: str, fonts_dir: str | None = None) -> str:
    """Hard-burn subtitles (ASS/SRT) into the frame.

    ``fonts_dir`` lets libass find fonts for scripts like Burmese/Thai that the
    system font store may not cover.
    """
    vf = f"subtitles={ass_or_srt}"
    if fonts_dir:
        vf += f":fontsdir={fonts_dir}"
    _run(["-i", video_path, "-vf", vf, out_path])
    return out_path


def compose(video_path: str, audio_path: str, out_path: str) -> str:
    """Mux a new audio track onto the original video (copy video stream)."""
    _run([
        "-i", video_path, "-i", audio_path,
        "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-shortest", out_path,
    ])
    return out_path
