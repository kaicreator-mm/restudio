"""Dubbed-video T2X provider (the flagship output).

Uses the media/tts.py and media/timing.py abstraction layers so it can run
locally (CosyVoice2 / edge-tts) or remotely (external TTS API).

Pipeline:
  1. For each segment: TTS synthesize segment.text (with voice clone + emotion).
  2. If the synthesized clip overflows its [start,end] slot, time-stretch with
     media.timing.fit() (capped at ±max_stretch).
  3. Place each clip at its absolute start_ms on a new vocal track.
  4. Re-mix vocal track + locked accompaniment from X2T meta. If the
     accompaniment is missing, behavior is EXPLICIT, controlled by the
     `on_missing_bgm` param: `silent` (default — vocal track only, never
     silently mixes unknown audio) or `original` (mix the source's audio,
     which still contains the original speech — opt-in).
  5. Optionally burn subtitles.
  6. Mux audio back onto original video.
"""

from __future__ import annotations

import os
import shutil
from typing import ClassVar

from restudio.contracts.segment import Segment, Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn
from restudio.media.ffmpeg_ops import _run, burn_subtitles, compose, mix, probe_duration_ms
from restudio.media.timing import get_time_stretch_adapter
from restudio.media.tts import get_tts_adapter
from restudio.providers.t2x import _ass


class DubbedVideoT2X:
    provider_id: ClassVar[str] = "cosyvoice2"
    output_format: ClassVar[str] = "dubbed_video"

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        return [
            ParamSpec(name="voice_clone", type="bool", default=True, label="Clone original voice"),
            ParamSpec(name="emotion_from_llm", type="bool", default=True, label="Use emotion labels"),
            ParamSpec(name="burn_ass", type="bool", default=True, label="Burn-in subtitles"),
            ParamSpec(name="max_stretch", type="float", default=0.12, label="Max time-stretch (±)"),
            ParamSpec(name="tts_backend", type="enum", default="auto",
                      choices=["auto", "local", "edge", "remote"], label="TTS backend"),
            ParamSpec(name="tts_model", type="enum", default="qwen3-tts",
                      choices=["qwen3-tts", "voxcpm2"],
                      label="TTS model (voxcpm2 covers more target languages)"),
            ParamSpec(name="align_backend", type="enum", default="auto",
                      choices=["auto", "ffmpeg", "remote"], label="Align backend"),
            ParamSpec(name="sub_font", type="str", default="", label="Subtitle font (blank=auto by language)"),
            ParamSpec(name="fonts_dir", type="str", default="", label="Extra fonts directory for burn-in"),
            ParamSpec(name="on_missing_bgm", type="enum", default="silent",
                      choices=["silent", "original"],
                      label="If no separated BGM: silent (vocals only) | original (mix source audio)"),
            ParamSpec(name="voice_id", type="str", default="",
                      label="Voice asset id (from the Voices library; empty = clone from source)"),
            ParamSpec(name="max_chars_per_line", type="int", default=0,
                      label="Subtitle max chars per line (0 = no wrapping; karaoke lines exempt)"),
            ParamSpec(name="max_cps", type="float", default=0,
                      label="Subtitle max chars/second (0 = no check)"),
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
            raise ValueError("dubbed_video requires a time-based source (timestamps).")
        if not source_media:
            raise ValueError("dubbed_video requires source_media path.")

        os.makedirs(workdir, exist_ok=True)
        segs_dir = os.path.join(workdir, "segments")
        os.makedirs(segs_dir, exist_ok=True)

        max_stretch = float(params.get("max_stretch", 0.12))
        voice_clone = bool(params.get("voice_clone", True))
        emotion_from_llm = bool(params.get("emotion_from_llm", True))
        tts_backend = params.get("tts_backend", "auto")
        align_backend = params.get("align_backend", "auto")

        # Voice asset library (D2): the orchestrator resolves params["voice_id"]
        # into these before calling us. A saved voice beats ad-hoc source cloning.
        voice_ref_audio = params.get("_voice_ref_audio") or None
        voice_ref_text = params.get("_voice_ref_text") or None

        # When consuming a merged Transcript, providers may specify the target
        # language / variant to read the correct text from Segment.meta.
        variant = params.get("target_lang") or params.get("variant")

        tts = self._resolve_tts_adapter(tts_backend, params.get("tts_model", "qwen3-tts"))
        aligner = get_time_stretch_adapter(align_backend)

        n = len(transcript.segments)
        segment_clips: list[tuple[int, str]] = []  # (start_ms, wav_path)

        for i, seg in enumerate(transcript.segments):
            text = seg.variant_text(variant).strip()
            if not text:
                continue
            if seg.start_ms is None or seg.end_ms is None:
                continue

            slot_ms = seg.end_ms - seg.start_ms
            out_wav = os.path.join(segs_dir, f"seg_{i:04d}.wav")

            # Reference audio for voice cloning: a saved voice asset (D2) wins;
            # otherwise cut a clip from the source around this segment.
            reference_wav = None
            if voice_ref_audio:
                reference_wav = voice_ref_audio
            elif voice_clone:
                reference_wav = self._cut_reference(source_media, seg, workdir)

            emotion = seg.meta.get("emotion") if emotion_from_llm else None

            on_progress(f"tts: segment {i + 1}/{n}", (i + 0.3) / max(n, 1))
            tts.synthesize(
                text,
                out_wav,
                reference_wav=reference_wav,
                # ref_text only matters with a reference clip (zero-shot cloning).
                ref_text=voice_ref_text if reference_wav else None,
                emotion=emotion,
                language=variant,  # target language of THIS output (e.g. 'my', 'th')
            )

            # Length alignment if the clip overflows its slot.
            clip_ms = self._audio_duration_ms(out_wav)
            if clip_ms > slot_ms:
                aligned = os.path.join(segs_dir, f"seg_{i:04d}_aligned.wav")
                _, fit_ok = aligner.fit(out_wav, slot_ms, aligned, max_ratio=max_stretch)
                if os.path.exists(aligned):
                    out_wav = aligned
                if not fit_ok:
                    on_progress(f"align: segment {i + 1} still overflows slot", (i + 0.7) / max(n, 1))

            segment_clips.append((seg.start_ms, out_wav))
            on_progress(f"segment {i + 1}/{n} ready", (i + 1) / max(n, 1))

        if not segment_clips:
            raise RuntimeError("No speakable segments found.")

        # Build vocal track by placing clips at absolute timestamps.
        total_ms = max(seg.end_ms for seg in transcript.segments if seg.end_ms is not None)
        vocal_track = self._build_vocal_track(segment_clips, total_ms, workdir)

        # Re-mix with locked accompaniment if available.
        accompaniment = transcript.meta.get("accompaniment_path")
        mixed = os.path.join(workdir, "mixed.wav")
        if accompaniment and os.path.exists(accompaniment):
            mix(vocal_track, accompaniment, mixed)
        elif params.get("on_missing_bgm", "silent") == "original":
            # OPT-IN legacy behavior: mix the source's own audio as background.
            # WARNING: it still contains the ORIGINAL speech, which will be
            # audible under the dub.
            on_progress(
                "WARNING: no separated accompaniment found; mixing ORIGINAL audio "
                "(contains original speech) under the dub.",
                0.85,
            )
            original_audio = os.path.join(workdir, "original_audio.wav")
            _run(["-i", source_media, "-vn", "-ac", "1", "-ar", "44100", original_audio])
            mix(vocal_track, original_audio, mixed)
        else:
            # Default 'silent': keep ONLY the dub vocal track. Never silently mix
            # unknown audio — surface the situation to the user instead.
            on_progress(
                "WARNING: no separated accompaniment found; keeping vocal track only "
                "(no background music). Set on_missing_bgm=original to mix in the "
                "source audio instead.",
                0.85,
            )
            shutil.copyfile(vocal_track, mixed)

        # Mux audio back onto video.
        video_with_audio = os.path.join(workdir, "dubbed_video.mp4")

        # D4: subtitle reading-rate diagnostics for the burned-in subtitles.
        max_chars = int(params.get("max_chars_per_line", 0) or 0)
        max_cps = float(params.get("max_cps", 0) or 0)
        flagged = _ass.flag_cps_overflows(transcript.segments, max_cps, variant)
        if flagged:
            on_progress(
                f"WARNING: {flagged} segment(s) exceed max_cps={max_cps} "
                "(see meta['cps_overflow'])",
                0.95,
            )

        if params.get("burn_ass", True):
            ass_path = self._build_ass(
                transcript, workdir, variant=variant, font=params.get("sub_font") or None,
                max_chars_per_line=max_chars,
            )
            burned = os.path.join(workdir, "burned.mp4")
            burn_subtitles(source_media, ass_path, burned, fonts_dir=params.get("fonts_dir") or None)
            compose(burned, mixed, video_with_audio)
        else:
            compose(source_media, mixed, video_with_audio)

        on_progress("dubbed video ready", 1.0)
        return video_with_audio

    def _resolve_tts_adapter(self, backend: str, tts_model: str = "qwen3-tts"):
        """Pick TTS adapter; fall back to Edge-TTS if local CosyVoice is unavailable.

        ``tts_model`` selects the engine on the remote model-api: ``qwen3-tts``
        (zh/en + 8 more) or ``voxcpm2`` (30 languages — needed for e.g. Burmese,
        Thai targets).
        """
        from restudio.media.tts import EdgeTTSAdapter, LocalCosyVoiceTTS

        if backend == "edge":
            return EdgeTTSAdapter()
        if backend == "remote":
            return get_tts_adapter("remote", model=tts_model)
        if backend in ("auto", "local"):
            try:
                from cosyvoice.cli.cosyvoice import CosyVoice2  # noqa: F401
                return LocalCosyVoiceTTS()
            except ImportError:
                if backend == "local":
                    raise RuntimeError("CosyVoice2 is not installed.")
                return EdgeTTSAdapter()
        raise ValueError(f"Unknown TTS backend: {backend}")

    @staticmethod
    def _cut_reference(source_media: str, seg: Segment, workdir: str) -> str | None:
        """Cut a 3-10s reference clip around the segment for voice cloning."""
        if seg.start_ms is None or seg.end_ms is None:
            return None
        ref_path = os.path.join(workdir, f"ref_{seg.id}.wav")
        # Center the reference on the segment; extend to at least 3s.
        mid = (seg.start_ms + seg.end_ms) // 2
        half = max((seg.end_ms - seg.start_ms) // 2, 1500)
        half = min(half, 5000)
        start = max(0, mid - half)
        duration = half * 2
        try:
            _run([
                "-ss", str(start / 1000.0),
                "-t", str(duration / 1000.0),
                "-i", source_media,
                "-vn", "-ac", "1", "-ar", "24000",
                ref_path,
            ])
            return ref_path
        except Exception:
            return None

    @staticmethod
    def _audio_duration_ms(path: str) -> int:
        """Duration via ffprobe (ffmpeg has no -show_entries; that's ffprobe-only)."""
        return probe_duration_ms(path)

    @staticmethod
    def _build_vocal_track(clips: list[tuple[int, str]], total_ms: int, workdir: str) -> str:
        """Use ffmpeg filter_complex to place clips at absolute timestamps."""
        vocal_track = os.path.join(workdir, "vocal_track.wav")
        if len(clips) == 1:
            start, path = clips[0]
            # Single clip: pad with silence then place at start.
            _run([
                "-i", path,
                "-filter_complex", f"adelay=delays={start}|{start}:all=1,apad=pad_dur={(total_ms - start) / 1000.0}",
                "-ar", "44100", "-ac", "1",
                vocal_track,
            ])
            return vocal_track

        # Multiple clips: adelay each, then amix.
        inputs = []
        filters = []
        for i, (start, path) in enumerate(clips):
            inputs.extend(["-i", path])
            filters.append(f"[{i}:a]adelay=delays={start}|{start}:all=1[a{i}]")
        mix_inputs = "".join(f"[a{i}]" for i in range(len(clips)))
        filters.append(
            f"{mix_inputs}amix=inputs={len(clips)}:duration=longest:normalize=0[outa]"
        )
        _run([
            *inputs,
            "-filter_complex", ";".join(filters),
            "-map", "[outa]",
            "-ar", "44100", "-ac", "1",
            vocal_track,
        ])
        return vocal_track

    @staticmethod
    def _build_ass(
        transcript: Transcript,
        workdir: str,
        variant: str | None = None,
        font: str | None = None,
        max_chars_per_line: int = 0,
    ) -> str:
        """ASS for bilingual subtitle burn-in, with word-level karaoke when available."""
        return _ass.build_ass_file(
            transcript,
            workdir,
            variant=variant,
            bilingual=True,
            karaoke=True,
            filename="subtitles.ass",
            font=font,
            max_chars_per_line=max_chars_per_line,
        )


# Kept for backward compatibility with any callers that imported it from here.
ms_to_ass = _ass.ms_to_ass
