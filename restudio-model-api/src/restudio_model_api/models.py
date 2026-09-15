from __future__ import annotations

from pydantic import BaseModel


class WordResponse(BaseModel):
    text: str
    start: float
    end: float


class SegmentResponse(BaseModel):
    text: str
    start: float
    end: float


class TranscriptionResponse(BaseModel):
    text: str
    language: str | None = None
    segments: list[SegmentResponse]


class AlignmentResponse(BaseModel):
    words: list[WordResponse]


class TTSResponse(BaseModel):
    audio_url: str


class StretchResponse(BaseModel):
    audio_url: str
    fit_ok: bool


class SeparationResponse(BaseModel):
    vocals_url: str
    accompaniment_url: str


class VADResponse(BaseModel):
    silences: list[SegmentResponse]


class DiarizationSegment(BaseModel):
    start: float
    end: float
    speaker: str


class DiarizationResponse(BaseModel):
    segments: list[DiarizationSegment]
