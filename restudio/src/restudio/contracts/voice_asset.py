"""Voice asset contract (D2)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class VoiceAsset(BaseModel):
    """A reusable reference recording for voice-cloning TTS."""

    id: str
    name: str = Field(..., description="Display name for the voice.")
    description: str = Field("", description="Optional human-readable description.")
    language: str = Field("", description="Language tag of the reference audio, e.g. 'zh'.")
    ref_audio_path: str = Field(..., description="Path to the reference wav file on disk.")
    ref_text: str = Field("", description="Transcript of the reference audio (zero-shot cloning).")
    created_at: str = ""
    updated_at: str = ""
