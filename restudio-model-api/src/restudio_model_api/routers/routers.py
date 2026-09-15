from __future__ import annotations

import os
import shutil

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import StreamingResponse

from ..config import settings
from ..dependencies import (
    get_align_engine,
    get_asr_engine,
    get_diar_engine,
    get_llm_proxy,
    get_sep_engine,
    get_stretch_engine,
    get_tts_engine,
    get_vad_engine,
    require_api_key,
    resolve_tts_model,
)
from ..models import (
    AlignmentResponse,
    DiarizationResponse,
    SeparationResponse,
    StretchResponse,
    TranscriptionResponse,
    TTSResponse,
    VADResponse,
)
from ..utils import file_url, make_workdir, output_path, save_upload

router_asr = APIRouter(prefix="/audio", tags=["asr"])
router_align = APIRouter(tags=["align"])
router_tts = APIRouter(tags=["tts"])
router_stretch = APIRouter(tags=["stretch"])
router_sep = APIRouter(tags=["separation"])
router_vad = APIRouter(tags=["vad"])
router_diar = APIRouter(tags=["diarization"])
router_llm = APIRouter(prefix="/v1", tags=["llm"])

_SENTENCE_END = frozenset({".", "?", "!", "。", "！", "？", "…"})


def _words_to_segments(words: list[dict[str, object]]) -> list[dict[str, object]]:
    """Group word-level timestamps into sentence-ish segments by punctuation."""
    segments: list[dict[str, object]] = []
    buf: list[dict[str, object]] = []
    for w in words:
        buf.append(w)
        text = str(w.get("text", "")).strip()
        if text and text[-1] in _SENTENCE_END and len(buf) >= 2:
            segments.append(
                {
                    "text": "".join(str(x.get("text", "")) for x in buf).strip(),
                    "start": float(buf[0]["start_time"]),
                    "end": float(buf[-1]["end_time"]),
                }
            )
            buf = []
    if buf:
        joined = "".join(str(x.get("text", "")) for x in buf).strip()
        if joined:
            segments.append(
                {
                    "text": joined,
                    "start": float(buf[0]["start_time"]),
                    "end": float(buf[-1]["end_time"]),
                }
            )
    return segments


@router_asr.post("/transcriptions", response_model=TranscriptionResponse)
async def transcribe(
    file: UploadFile = File(...),
    language: str | None = Form(default=None),
    align: bool = Form(default=True),
    granularity: str = Form(default="sentence"),
    _api_key: None = Depends(require_api_key),
) -> dict[str, object]:
    workdir = make_workdir()
    try:
        audio_path = await save_upload(file, workdir)
        parsed = get_asr_engine().transcribe(audio_path, language=language)
        text = str(parsed.get("transcription", ""))
        language_out = str(parsed.get("language", language or "auto"))

        if align and text:
            words = get_align_engine().align(audio_path, text, language=language_out)
            if granularity == "paragraph":
                segments = (
                    [{"text": text, "start": float(words[0]["start_time"]), "end": float(words[-1]["end_time"])}]
                    if words
                    else []
                )
            elif granularity == "word":
                segments = [
                    {"text": str(w["text"]), "start": float(w["start_time"]), "end": float(w["end_time"])}
                    for w in words
                ]
            else:
                segments = _words_to_segments(words)
        else:
            segments = [{"text": text, "start": 0.0, "end": 0.0}]

        return {"text": text, "language": language_out, "segments": segments}
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


@router_align.post("/align", response_model=AlignmentResponse)
async def align(
    file: UploadFile = File(...),
    transcript: str = Form(...),
    language: str | None = Form(default="English"),
    _api_key: None = Depends(require_api_key),
) -> dict[str, object]:
    workdir = make_workdir()
    try:
        audio_path = await save_upload(file, workdir)
        words = get_align_engine().align(audio_path, transcript, language=language)
        # The engine emits ``start_time``/``end_time``; normalise to the
        # WordResponse contract (text/start/end) so validation passes.
        return {
            "words": [
                {
                    "text": str(w.get("text", "")),
                    "start": float(w.get("start", w.get("start_time", 0.0))),
                    "end": float(w.get("end", w.get("end_time", 0.0))),
                }
                for w in words
            ]
        }
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


@router_tts.post("/tts", response_model=TTSResponse)
async def tts(
    text: str = Form(...),
    reference_audio: UploadFile | None = File(default=None),
    ref_text: str | None = Form(default=None),
    language: str | None = Form(default="Chinese"),
    emotion: str | None = Form(default=None),  # accepted for API compatibility; ignored by Base model
    model: str | None = Form(default=None),  # "qwen3-tts" (default) | "voxcpm2" | raw HF checkpoint id
    _api_key: None = Depends(require_api_key),
) -> dict[str, str]:
    _ = emotion  # not used by Qwen3-TTS Base; kept for restudio adapter compatibility
    workdir = make_workdir()
    try:
        ref_path = None
        if reference_audio:
            ref_path = await save_upload(reference_audio, workdir)
        out_path = output_path(".wav")
        get_tts_engine(resolve_tts_model(model)).synthesize(
            text,
            out_path,
            ref_audio=ref_path,
            ref_text=ref_text,
            language=language,
        )
        return {"audio_url": file_url(os.path.basename(out_path))}
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


@router_stretch.post("/stretch", response_model=StretchResponse)
async def stretch(
    file: UploadFile = File(...),
    target_ms: int = Form(...),
    max_ratio: float = Form(default=0.12),
    _api_key: None = Depends(require_api_key),
) -> dict[str, object]:
    workdir = make_workdir()
    try:
        audio_path = await save_upload(file, workdir)
        out_path = output_path(".wav")
        fit_ok = get_stretch_engine().fit(audio_path, target_ms, out_path, max_ratio)
        return {"audio_url": file_url(os.path.basename(out_path)), "fit_ok": fit_ok}
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


@router_sep.post("/separate", response_model=SeparationResponse)
async def separate(
    file: UploadFile = File(...),
    _api_key: None = Depends(require_api_key),
) -> dict[str, str]:
    workdir = make_workdir()
    try:
        audio_path = await save_upload(file, workdir)
        out_dir = os.path.join(workdir, "sep")
        vocals, accompaniment = get_sep_engine().separate(audio_path, out_dir)
        vocals_dest = output_path(".wav")
        accomp_dest = output_path(".wav")
        shutil.copy(vocals, vocals_dest)
        shutil.copy(accompaniment, accomp_dest)
        return {
            "vocals_url": file_url(os.path.basename(vocals_dest)),
            "accompaniment_url": file_url(os.path.basename(accomp_dest)),
        }
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


@router_vad.post("/vad", response_model=VADResponse)
async def vad(
    file: UploadFile = File(...),
    min_silence_ms: int = Form(default=1500),
    _api_key: None = Depends(require_api_key),
) -> dict[str, object]:
    workdir = make_workdir()
    try:
        audio_path = await save_upload(file, workdir)
        anchors = get_vad_engine().silence_anchors(audio_path, min_silence_ms)
        return {"silences": [{"start": s, "end": e} for s, e in anchors]}
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


@router_diar.post("/diarize", response_model=DiarizationResponse)
async def diarize(
    file: UploadFile = File(...),
    _api_key: None = Depends(require_api_key),
) -> dict[str, object]:
    workdir = make_workdir()
    try:
        audio_path = await save_upload(file, workdir)
        turns = get_diar_engine().diarize(audio_path)
        return {"segments": [{"start": s, "end": e, "speaker": spk} for s, e, spk in turns]}
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


@router_llm.post("/chat/completions")
async def chat_completions(request: Request) -> StreamingResponse:
    body = await request.body()
    headers = {"Content-Type": "application/json"}
    if settings.llm_api_key:
        headers["Authorization"] = f"Bearer {settings.llm_api_key}"
    proxy = get_llm_proxy()
    return StreamingResponse(
        proxy.stream(body, headers),
        media_type="application/json",
    )
