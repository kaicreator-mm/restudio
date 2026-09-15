"""Shared primitives for provider interfaces.

ParamSpec is how a provider DECLARES what configuration it accepts. This is the
mechanism behind "config follows implementation, not stage": the UI renders a
node's config form from the selected provider's param_schema(), so the same slot
shows different fields depending on what's plugged in (e.g. faster_whisper shows
VAD/diarization toggles; a multimodal-LLM x2t provider shows a `prompt` field).

In MVP the schema is consumed lightly (validation + which fields to show). In V1
it feeds an auto-generated form (RJSF). Design the data now; defer the auto-form.
"""

from __future__ import annotations

from typing import Any, Callable, Literal

from pydantic import BaseModel

# Called by providers to report fine-grained progress, e.g.
#   on_progress("synthesizing sentence 5/120", 0.04)
ProgressFn = Callable[[str, float], None]


class ParamSpec(BaseModel):
    """Declares one configurable parameter of a provider."""

    name: str
    type: Literal["str", "int", "float", "bool", "prompt", "enum"]
    default: Any = None
    label: str = ""
    required: bool = False
    choices: list[str] | None = None  # for type == "enum"

    @property
    def is_prompt(self) -> bool:
        # `prompt`-typed params are LLM instructions. A provider that declares one
        # is, by definition, an LLM-class implementation for that slot.
        return self.type == "prompt"
