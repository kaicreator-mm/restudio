"""faster-whisper X2T provider (DETERMINISTIC ASR).

Uses the `media.asr` abstraction layer so it can run locally (faster-whisper) or
remotely (external ASR API) depending on `params["backend"]`.

Pipeline inside transcribe():
  1. If source is video -> extract audio via media.ffmpeg_ops.extract_audio().
  2. If params["separate_bgm"]: run media.separation.get_separator() to split vocals /
     accompaniment. Keep the accompaniment path on Transcript.meta so T2X can re-mix
     it (BGM preservation, F1.3). Transcribe the VOCAL track. When the caller passes
     a persistent `workdir` (the orchestrator does), separation outputs are written
     there so the accompaniment survives until T2X.
  3. Run ASR adapter (local faster-whisper or remote API) with word timestamps.
  3.5 If params["align_backend"] != "off": refine word-level timestamps via
     media.alignment (forced alignment over the joined transcript, then greedy
     distribution onto segments -> meta["word_timestamps"]). Failures warn only.
  4. If params["vad_silence_protect"]: detect long silences via media.vad and carry
     them as `Transcript.meta["silence_anchors"]` (F1.4). Segments are NOT split:
     splitting would duplicate a segment's full text into every sub-part. Teaching
     pauses are preserved anyway because dubbing places audio at absolute ms.
  5. If params["diarization"]: run media.diarization and map speaker labels onto
     segments by time overlap (F1.5).
  6. Build Segment list with absolute ms timestamps. source_kind is time-based, so
     timestamps MUST be set.

Notes
-----
- Heavy deps are optional extras and imported lazily inside the adapters, not here.
- Timestamps are the canonical clock for the whole project.
"""

from __future__ import annotations

import os
import tempfile
from typing import ClassVar
import shutil
from contextlib import contextmanager

from restudio.contracts.segment import Segment, SourceKind, Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn
from restudio.media.alignment import distribute_words_to_segments, get_align_adapter
from restudio.media.asr import get_asr_adapter
from restudio.media.diarization import get_diarizer
from restudio.media.ffmpeg_ops import extract_audio
from restudio.media.separation import get_separator
from restudio.media.vad import get_vad_adapter


@contextmanager
def _x2t_workdir():
    d = tempfile.mkdtemp(prefix="restudio_x2t_")
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


class FasterWhisperX2T:
    provider_id: ClassVar[str] = "faster_whisper"

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        return [
            ParamSpec(name="model", type="enum", default="large-v3",
                      choices=["large-v3-turbo", "large-v3", "medium", "small"], label="ASR model"),
            ParamSpec(name="backend", type="enum", default="auto",
                      choices=["auto", "local", "remote"], label="ASR backend"),
            ParamSpec(name="align_backend", type="enum", default="off",
                      choices=["off", "remote", "local"], label="Word-level alignment"),
            ParamSpec(name="separate_bgm", type="bool", default=True, label="Separate background music"),
            ParamSpec(name="sep_backend", type="enum", default="auto",
                      choices=["auto", "local", "remote"], label="Separation backend"),
            ParamSpec(name="diarization", type="bool", default=False, label="Speaker diarization"),
            ParamSpec(name="diar_backend", type="enum", default="auto",
                      choices=["auto", "local", "remote"], label="Diarization backend"),
            ParamSpec(name="vad_silence_protect", type="bool", default=True, label="Protect teaching pauses"),
            ParamSpec(name="vad_backend", type="enum", default="auto",
                      choices=["auto", "local", "remote"], label="VAD backend"),
            ParamSpec(name="language", type="str", default="", label="Source language (blank=auto)"),
        ]

    def transcribe(
        self,
        input_path: str,
        source_kind: SourceKind,
        params: dict,
        on_progress: ProgressFn,
        workdir: str | None = None,
    ) -> Transcript:
        if workdir is not None:
            # Persistent project-owned dir: artifacts written here (e.g. the
            # separated accompaniment) MUST survive for downstream stages.
            os.makedirs(workdir, exist_ok=True)
            return self._transcribe(input_path, source_kind, params, on_progress, workdir)
        # No persistent dir given (unit tests / direct calls): scratch temp dir.
        with _x2t_workdir() as scratch:
            return self._transcribe(input_path, source_kind, params, on_progress, scratch)

    def _transcribe(
        self,
        input_path: str,
        source_kind: SourceKind,
        params: dict,
        on_progress: ProgressFn,
        workdir: str,
    ) -> Transcript:
        # 1. Extract audio if needed.
        if source_kind == SourceKind.VIDEO:
            audio_path = os.path.join(workdir, "audio.wav")
            extract_audio(input_path, audio_path, sr=16000)
        else:
            audio_path = input_path

        meta: dict = {}

        # 2. Optional vocal separation.
        if params.get("separate_bgm", True):
            try:
                sep = get_separator(params.get("sep_backend", "auto"))
                vocals_path, accompaniment_path = sep.separate(audio_path, workdir)
                meta["accompaniment_path"] = accompaniment_path
                audio_path = vocals_path
            except Exception as exc:
                # Separation is a quality enhancer, not a hard blocker.
                on_progress(f"WARNING: separation failed, using original audio: {exc}", 0.0)

        # 3. Run ASR.
        asr = get_asr_adapter(
            params.get("backend", "auto"),
            model_size=params.get("model", "large-v3"),
        )
        transcript = asr.transcribe(
            audio_path,
            language=params.get("language") or None,
            on_progress=lambda msg, frac: on_progress(f"asr: {msg}", 0.2 + 0.5 * frac),
        )

        # 3.5 Optional forced alignment (D3): refine word-level timestamps for
        # the whole transcript, then distribute them onto the ASR segments.
        # Quality enhancer only — every failure warns and leaves ASR output as-is.
        align_backend = params.get("align_backend", "off")
        if align_backend and align_backend != "off" and transcript.segments:
            try:
                on_progress("align: refining word timestamps", 0.75)
                aligner = get_align_adapter(align_backend)
                joined = " ".join(s.text for s in transcript.segments)
                words = aligner.align(
                    audio_path, joined, language=params.get("language") or None
                )
                aligned = distribute_words_to_segments(transcript.segments, words)
                if aligned is None:
                    on_progress(
                        "WARNING: alignment does not match transcript; keeping ASR timestamps",
                        0.0,
                    )
                else:
                    transcript = transcript.model_copy(update={"segments": aligned})
            except Exception as exc:
                on_progress(f"WARNING: alignment failed: {exc}", 0.0)

        # 4. VAD silence protection (F1.4). Anchors are carried as metadata only;
        # do NOT split segments (splitting duplicated each segment's full text
        # into every sub-part, which downstream then translated/spoke N times).
        # Dubbing preserves the pauses anyway via absolute-ms placement.
        if params.get("vad_silence_protect", True):
            try:
                vad = get_vad_adapter(params.get("vad_backend", "auto"))
                anchors = vad.silence_anchors(audio_path)
                meta["silence_anchors"] = [[int(s), int(e)] for s, e in anchors]
            except Exception as exc:
                on_progress(f"WARNING: vad failed: {exc}", 0.0)

        # 5. Speaker diarization.
        if params.get("diarization", False):
            try:
                diar = get_diarizer(params.get("diar_backend", "auto"))
                turns = diar.diarize(audio_path)
                transcript.segments = _assign_speakers(transcript.segments, turns)
            except Exception as exc:
                on_progress(f"WARNING: diarization failed: {exc}", 0.0)

        # Preserve source_kind from caller (VIDEO or AUDIO).
        transcript = transcript.model_copy(update={"source_kind": source_kind})
        if meta:
            transcript.meta.update(meta)

        on_progress("x2t: done", 1.0)
        return transcript


def _assign_speakers(segments: list[Segment], turns: list[tuple[float, float, str]]) -> list[Segment]:
    """Map diarization turns onto segments by maximal overlap."""
    if not turns:
        return segments

    for s in segments:
        if s.start_ms is None or s.end_ms is None:
            continue
        best_speaker = None
        best_overlap = 0
        for t_start, t_end, speaker in turns:
            overlap = max(0, min(s.end_ms, int(t_end * 1000)) - max(s.start_ms, int(t_start * 1000)))
            if overlap > best_overlap:
                best_overlap = overlap
                best_speaker = speaker
        s.speaker_id = best_speaker
    return segments
