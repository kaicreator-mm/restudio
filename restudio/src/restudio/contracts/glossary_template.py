"""Glossary template contract.

A GlossaryTemplate adds language-pair metadata to a raw glossary so users can
pick the right dictionary for a given project.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class GlossaryTemplate(BaseModel):
    """Reusable glossary metadata + its terms."""

    id: str
    name: str = Field(..., description="Display name for the glossary.")
    description: str = Field("", description="Optional human-readable description.")
    source_lang: str = Field("", description="Source language tag, e.g. 'en' or 'ja'.")
    target_lang: str = Field("", description="Target language tag, e.g. 'zh-CN'.")
    created_at: str = ""
    updated_at: str = ""
