from __future__ import annotations

import os
import subprocess
import warnings
from typing import Any


class ASREngine:
    """Qwen3-ASR wrapper. Lazy-loads model and processor on first use."""

    def __init__(self, model_id: str, device: str, dtype: str, max_new_tokens: int = 2048):
        self.model_id = model_id
        self.device = device
        self.dtype_name = dtype
        self.max_new_tokens = max_new_tokens
        self._processor: Any = None
        self._model: Any = None

    def _load(self) -> None:
        if self._model is not None:
            return
        import torch
        from transformers import AutoModelForMultimodalLM, AutoProcessor

        self._processor = AutoProcessor.from_pretrained(self.model_id, trust_remote_code=True)
        self._model = AutoModelForMultimodalLM.from_pretrained(
            self.model_id,
            torch_dtype=getattr(torch, self.dtype_name, torch.float16),
            device_map=self.device,
            trust_remote_code=True,
        )
        self._model.eval()

    def transcribe(self, audio_path: str, language: str | None = None) -> dict[str, Any]:
        self._load()
        import torch

        req_kwargs: dict[str, Any] = {"audio": audio_path}
        if language:
            req_kwargs["language"] = language
        inputs = self._processor.apply_transcription_request(**req_kwargs).to(
            self._model.device, dtype=self._model.dtype
        )

        with torch.inference_mode():
            output_ids = self._model.generate(**inputs, max_new_tokens=self.max_new_tokens)
        generated_ids = output_ids[:, inputs["input_ids"].shape[1] :]
        parsed = self._processor.decode(generated_ids, return_format="parsed")[0]
        return parsed


class AlignEngine:
    """Qwen3-ForcedAligner wrapper."""

    def __init__(self, model_id: str, device: str, dtype: str):
        self.model_id = model_id
        self.device = device
        self.dtype_name = dtype
        self._processor: Any = None
        self._model: Any = None

    def _load(self) -> None:
        if self._model is not None:
            return
        import torch
        from transformers import AutoModelForTokenClassification, AutoProcessor

        self._processor = AutoProcessor.from_pretrained(self.model_id, trust_remote_code=True)
        self._model = AutoModelForTokenClassification.from_pretrained(
            self.model_id,
            torch_dtype=getattr(torch, self.dtype_name, torch.float16),
            device_map=self.device,
            trust_remote_code=True,
        )
        self._model.eval()

    def align(
        self,
        audio_path: str,
        transcript: str,
        language: str | None = None,
    ) -> list[dict[str, Any]]:
        self._load()
        import torch

        if not language:
            language = "English"
        aligner_inputs, word_lists = self._processor.prepare_forced_aligner_inputs(
            audio=audio_path, transcript=transcript, language=language
        )
        aligner_inputs = aligner_inputs.to(self._model.device, dtype=self._model.dtype)

        with torch.inference_mode():
            outputs = self._model(**aligner_inputs)

        timestamps = self._processor.decode_forced_alignment(
            logits=outputs.logits,
            input_ids=aligner_inputs["input_ids"],
            word_lists=word_lists,
            timestamp_token_id=self._model.config.timestamp_token_id,
        )[0]
        return timestamps


class TTSEngine:
    """Qwen3-TTS Base wrapper for voice-clone synthesis."""

    def __init__(self, model_id: str, device: str, dtype: str):
        self.model_id = model_id
        self.device = device
        self.dtype_name = dtype
        self._model: Any = None

    def _load(self) -> None:
        if self._model is not None:
            return
        import torch
        from qwen_tts import Qwen3TTSModel

        attn = "flash_attention_2"
        try:
            import flash_attn  # noqa: F401
        except Exception:
            attn = "sdpa"
            warnings.warn(
                "FlashAttention 2 not installed/incompatible; falling back to sdpa. This is expected on V100 (sm70).",
                stacklevel=2,
            )

        self._model = Qwen3TTSModel.from_pretrained(
            self.model_id,
            device_map=self.device,
            torch_dtype=getattr(torch, self.dtype_name, torch.float16),
            attn_implementation=attn,
        )

    def synthesize(
        self,
        text: str,
        out_wav: str,
        ref_audio: str | None = None,
        ref_text: str | None = None,
        language: str | None = None,
    ) -> str:
        self._load()
        import soundfile as sf

        language = _qwen_language(language) or "Chinese"
        if not ref_audio:
            raise ValueError("Qwen3-TTS Base requires a reference_audio file for voice cloning.")

        kwargs: dict[str, Any] = {
            "text": text,
            "language": language,
            "ref_audio": ref_audio,
        }
        if ref_text:
            kwargs["ref_text"] = ref_text
        else:
            kwargs["x_vector_only_mode"] = True

        wavs, sr = self._model.generate_voice_clone(**kwargs)
        sf.write(out_wav, wavs[0], sr)
        return out_wav


#: ISO-style tags -> Qwen3-TTS language names. Qwen3-TTS covers ~10 languages;
#: restudio sends target tags like 'my', 'th', 'zh-CN', so normalize what we can
#: and pass anything else through (the engine will reject unsupported ones).
_QWEN_LANG_ALIASES = {
    "zh": "Chinese",
    "zh-cn": "Chinese",
    "zh_cn": "Chinese",
    "chinese": "Chinese",
    "en": "English",
    "english": "English",
    "ja": "Japanese",
    "ko": "Korean",
    "de": "German",
    "fr": "French",
    "ru": "Russian",
    "pt": "Portuguese",
    "es": "Spanish",
    "it": "Italian",
}


def _qwen_language(language: str | None) -> str | None:
    if not language:
        return None
    return _QWEN_LANG_ALIASES.get(language.strip().lower(), language.strip())


class VoxCPMTTSEngine:
    """openbmb/VoxCPM2 wrapper — voice-clone TTS for ~30 languages at 48 kHz.

    Qwen3-TTS cannot speak restudio's small-language targets (Burmese, Thai, ...);
    this engine is the fallback for those. Loaded via transformers with
    ``trust_remote_code`` and dispatched duck-typed, because VoxCPM releases
    differ in their entry points — if a checkpoint exposes none of the known
    methods, synthesize() raises with guidance instead of guessing.
    """

    def __init__(self, model_id: str, device: str, dtype: str):
        self.model_id = model_id
        self.device = device
        self.dtype_name = dtype
        self._model: Any = None

    def _load(self) -> None:
        if self._model is not None:
            return
        import torch
        from transformers import AutoModel

        self._model = AutoModel.from_pretrained(
            self.model_id,
            torch_dtype=getattr(torch, self.dtype_name, torch.float16),
            device_map=self.device,
            trust_remote_code=True,
        )
        self._model.eval()

    def synthesize(
        self,
        text: str,
        out_wav: str,
        ref_audio: str | None = None,
        ref_text: str | None = None,
        language: str | None = None,
    ) -> str:
        self._load()
        import soundfile as sf

        generate = (
            getattr(self._model, "generate_voice_clone", None)
            or getattr(self._model, "tts", None)
            or getattr(self._model, "infer", None)
        )
        if generate is None:
            raise RuntimeError(
                f"{self.model_id} exposes no known TTS entry point (looked for "
                "generate_voice_clone/tts/infer). Update VoxCPMTTSEngine to this "
                "checkpoint's API."
            )

        kwargs: dict[str, Any] = {"text": text}
        if ref_audio:
            kwargs["ref_audio"] = ref_audio
        if ref_text:
            kwargs["ref_text"] = ref_text
        if language:
            kwargs["language"] = language

        wav, sr = self._as_waveform(generate(**kwargs))
        sf.write(out_wav, wav, sr)
        return out_wav

    @staticmethod
    def _as_waveform(result: Any) -> tuple[Any, int]:
        """Normalize engine output to ``(waveform, sample_rate)``.

        Accepted shapes: ``wav``, ``(wav, sr)``, ``[wav]`` and ``[(wav, sr)]``.
        """
        import numpy as np

        sr = 48000  # VoxCPM2 is a 48 kHz model
        wav = result
        if isinstance(wav, (list, tuple)) and len(wav) == 1:
            wav = wav[0]  # some engines wrap the result in a 1-element container
        if isinstance(wav, tuple) and len(wav) == 2:
            wav, result_sr = wav
            sr = int(result_sr)
        if hasattr(wav, "cpu"):  # torch tensor
            wav = wav.cpu().numpy()
        wav = np.asarray(wav, dtype="float32")
        if wav.ndim > 1:
            wav = wav[0]
        return wav, sr


class StretchEngine:
    """Pitch-preserving time-stretch. Prefers pyrubberband; falls back to ffmpeg atempo."""

    def fit(
        self,
        audio_path: str,
        target_ms: int,
        out_path: str,
        max_ratio: float = 0.12,
    ) -> bool:
        try:
            import librosa
            import pyrubberband as pyrb
        except Exception:
            return self._ffmpeg_fit(audio_path, target_ms, out_path, max_ratio)

        y, sr = librosa.load(audio_path, sr=None, mono=True)
        current_ms = len(y) / sr * 1000
        ratio = target_ms / current_ms
        fit_ok = True
        if ratio > 1 + max_ratio:
            ratio = 1 + max_ratio
            fit_ok = False
        elif ratio < 1 - max_ratio:
            ratio = 1 - max_ratio
            fit_ok = False

        y_stretch = pyrb.time_stretch(y, sr, rate=ratio)
        import soundfile as sf

        sf.write(out_path, y_stretch, sr)
        return fit_ok

    def _ffmpeg_fit(
        self,
        audio_path: str,
        target_ms: int,
        out_path: str,
        max_ratio: float,
    ) -> bool:
        current_ms = self._duration_ms(audio_path)
        ratio = target_ms / current_ms
        fit_ok = True
        if ratio > 1 + max_ratio:
            ratio = 1 + max_ratio
            fit_ok = False
        elif ratio < 1 - max_ratio:
            ratio = 1 - max_ratio
            fit_ok = False

        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                audio_path,
                "-filter:a",
                f"atempo={ratio:.4f}",
                out_path,
            ],
            check=True,
            capture_output=True,
        )
        return fit_ok

    @staticmethod
    def _duration_ms(audio_path: str) -> float:
        out = subprocess.run(
            [
                "ffprobe",
                "-v",
                "quiet",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprintwrappers=1:nokey=1",
                audio_path,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return float(out.stdout.strip()) * 1000


class SeparationEngine:
    """Demucs vocal/accompaniment separation."""

    def __init__(self, model: str = "htdemucs"):
        self.model = model

    def separate(self, audio_path: str, out_dir: str) -> tuple[str, str]:
        import demucs.separate

        os.makedirs(out_dir, exist_ok=True)
        demucs.separate.main(["--two-stems", "vocals", "-n", self.model, "-o", out_dir, audio_path])
        model_dir = os.path.join(out_dir, self.model)
        vocals = os.path.join(model_dir, "vocals.wav")
        accompaniment = os.path.join(model_dir, "no_vocals.wav")
        if not os.path.exists(vocals) or not os.path.exists(accompaniment):
            raise RuntimeError(f"Demucs did not produce expected outputs in {model_dir}")
        return vocals, accompaniment


class VADEngine:
    """Silero VAD wrapper producing silence anchors."""

    def __init__(self, threshold: float = 0.5):
        self.threshold = threshold

    def silence_anchors(self, audio_path: str, min_silence_ms: int = 1500) -> list[tuple[float, float]]:
        import torch

        model, utils = torch.hub.load(
            "snakers4/silero-vad",
            model="silero_vad",
            force_reload=False,
            onnx=False,
        )
        get_speech_timestamps, *_ = utils
        wav = self._read_wav(audio_path)
        speech_timestamps = get_speech_timestamps(
            wav,
            model,
            threshold=self.threshold,
            sampling_rate=16000,
            return_seconds=True,
        )
        anchors: list[tuple[float, float]] = []
        prev_end = 0.0
        for ts in speech_timestamps:
            start = ts["start"]
            if start - prev_end >= min_silence_ms / 1000.0:
                anchors.append((prev_end, start))
            prev_end = ts["end"]
        return anchors

    @staticmethod
    def _read_wav(audio_path: str) -> Any:
        import torch
        from scipy import signal as scipy_signal
        from scipy.io import wavfile

        sr, wav = wavfile.read(audio_path)
        if wav.ndim > 1:
            wav = wav.mean(axis=1)
        if sr != 16000:
            num = int(len(wav) * 16000 / sr)
            wav = scipy_signal.resample(wav, num)
        return torch.tensor(wav, dtype=torch.float32)


class DiarizationEngine:
    """pyannote.audio speaker diarization wrapper."""

    def __init__(self, model: str = "pyannote/speaker-diarization-3.1", token: str | None = None):
        self.model = model
        self.token = token
        self._pipeline: Any = None

    def _load(self) -> None:
        if self._pipeline is not None:
            return
        from pyannote.audio import Pipeline

        self._pipeline = Pipeline.from_pretrained(self.model, use_auth_token=self.token)

    def diarize(self, audio_path: str) -> list[tuple[float, float, str]]:
        self._load()
        diarization = self._pipeline(audio_path)
        return [(turn.start, turn.end, speaker) for turn, _, speaker in diarization.itertracks(yield_label=True)]


class LLMProxy:
    """Minimal async pass-through to the configured LLM provider."""

    def __init__(self, base_url: str, api_key: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    async def stream(self, body: bytes, headers: dict[str, str]):
        import httpx

        async with httpx.AsyncClient(timeout=300.0) as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                content=body,
                headers=headers,
            ) as resp:
                async for chunk in resp.aiter_bytes():
                    yield chunk
