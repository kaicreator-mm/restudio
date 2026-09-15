"""LLM abstraction layer.

Heavy dependencies (openai) are optional extras. Adapters are imported lazily inside
the factory so the mock spine stays green with zero heavy deps.

Selection happens via ``params['llm_backend']`` or the factory directly.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import random
import re
import shutil
import tempfile
import time
from typing import ClassVar, Protocol, runtime_checkable

from restudio.config import settings
from restudio.contracts.segment import Segment, SourceKind, Transcript


@runtime_checkable
class LLMAdapter(Protocol):
    """Common interface for any LLM implementation."""

    def chat(
        self,
        system: str | None,
        user: str,
        model: str,
        temperature: float,
        max_tokens: int | None = None,
    ) -> str: ...


class OpenAIAdapter:
    """Any OpenAI-compatible endpoint: DeepSeek, Qwen, OpenAI, Ollama, vLLM, etc."""

    name: ClassVar[str] = "openai"

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
    ):
        self.base_url = base_url or settings.llm_base_url
        self.api_key = api_key or settings.llm_api_key or "not-needed"
        # D7 cost observability: accumulate the usage the endpoint reports so
        # callers (LLMT2T -> orchestrator -> UI) can surface token spend.
        self.usage = {
            "calls": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }

    def _client(self):
        try:
            from openai import OpenAI
        except ImportError as e:  # pragma: no cover
            raise RuntimeError("Install `openai` to use the LLM provider: pip install openai") from e
        return OpenAI(base_url=self.base_url, api_key=self.api_key)

    def chat(
        self,
        system: str | None,
        user: str,
        model: str,
        temperature: float,
        max_tokens: int | None = None,
    ) -> str:
        client = self._client()
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": user})
        kwargs: dict = {"model": model, "temperature": temperature, "messages": messages}
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        resp = _with_retry(lambda: client.chat.completions.create(**kwargs))
        self.usage["calls"] += 1
        usage = getattr(resp, "usage", None)
        if usage is not None:
            for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
                self.usage[key] += int(getattr(usage, key, 0) or 0)
        return resp.choices[0].message.content or ""

def _with_retry(fn, max_retries=3, base_delay=1.0):
    """Call ``fn`` with exponential backoff and jitter.

    Retries on any exception to cover transient network / API errors. Only
    the final exception is raised after ``max_retries`` attempts.
    """
    last_exc = None
    for attempt in range(max_retries):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if attempt == max_retries - 1:
                raise
            time.sleep(base_delay * (2 ** attempt) + random.random())
    raise last_exc  # pragma: no cover


class MockLLMAdapter:
    """Deterministic canned responses for tests and the mock spine.

    The adapter looks for well-known patterns in the ``user`` prompt and returns a
    JSON array matching the expected output shape. If no pattern matches, it returns
    an empty JSON array.
    """

    name: ClassVar[str] = "mock"

    def __init__(self, responses: list[str] | None = None):
        self.responses = responses or []
        self._call_index = 0

    def chat(
        self,
        system: str | None,
        user: str,
        model: str,
        temperature: float,
        max_tokens: int | None = None,
    ) -> str:
        if self._call_index < len(self.responses):
            response = self.responses[self._call_index]
            self._call_index += 1
            return response

        # Fallback: try to extract ids from the user payload and echo empty text.
        try:
            start = user.rfind("[")
            end = user.rfind("]")
            if start != -1 and end != -1 and end > start:
                payload = json.loads(user[start : end + 1])
                return json.dumps(
                    [{"id": item.get("id", ""), "text": item.get("text", "")} for item in payload],
                    ensure_ascii=False,
                )
        except Exception:
            pass
        return "[]"


def repair_json_array(text: str) -> list[dict]:
    """Best-effort repair of an LLM response that should contain a JSON array.

    Handles markdown fences, trailing commas, single-quoted strings, and stray
    text before/after the array. Returns an empty list if the JSON cannot be
    recovered.
    """
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:].lstrip()

    start, end = text.find("["), text.rfind("]")
    if start == -1 or end == -1 or end <= start:
        return []

    candidate = text[start : end + 1]

    for cleaner in (
        lambda s: s,
        lambda s: re.sub(r",(\s*[\]}])", r"\1", s),
        lambda s: re.sub(r"(?<!\\)'", '"', s),
    ):
        try:
            data = json.loads(cleaner(candidate))
            return data if isinstance(data, list) else []
        except Exception:
            continue

    return []


def get_llm_adapter(backend: str = "auto", **kwargs) -> LLMAdapter:
    """Factory used by providers to pick an LLM adapter."""
    backend = backend.lower()
    if backend in ("auto", "openai"):
        return OpenAIAdapter(**kwargs)
    if backend == "mock":
        return MockLLMAdapter(**kwargs)
    raise ValueError(f"Unknown LLM backend: {backend}")


def _parse_multimodal_response(raw: str, source_kind: SourceKind) -> Transcript:
    """Parse a multimodal LLM transcription response into a Transcript.

    Tries JSON array first (with optional start_ms/end_ms), then falls back to
    a single segment containing the raw text.
    """
    items = repair_json_array(raw)
    if items:
        segments: list[Segment] = []
        for i, it in enumerate(items):
            text = it.get("text", "")
            if not text:
                continue
            start_ms = it.get("start_ms")
            end_ms = it.get("end_ms")
            # Only trust timestamps for time-based sources.
            if not source_kind.is_time_based:
                start_ms = None
                end_ms = None
            segments.append(
                Segment(
                    id=f"seg_{i:04d}",
                    text=text,
                    start_ms=int(start_ms) if start_ms is not None else None,
                    end_ms=int(end_ms) if end_ms is not None else None,
                )
            )
        return Transcript(source_kind=source_kind, segments=segments)

    text = raw.strip()
    if not text:
        return Transcript(source_kind=source_kind, segments=[])
    return Transcript(
        source_kind=source_kind,
        segments=[Segment(id="seg_0000", text=text)],
    )


class MultimodalOpenAIAdapter:
    """OpenAI-compatible multimodal chat for audio/video/image transcription.

    Sends the source file as a base64 data URI (or text for plain-text files)
    to a vision/audio-capable model and parses the returned transcript. For
    VIDEO, the audio track is extracted first (B4): uploading the whole video
    container is wasteful and exceeds most request-size limits, and visual
    understanding is V1+.
    """

    name: ClassVar[str] = "multimodal_openai"

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
    ):
        self.base_url = base_url or settings.llm_base_url
        self.api_key = api_key or settings.llm_api_key or "not-needed"

    def _client(self):
        try:
            from openai import OpenAI
        except ImportError as e:  # pragma: no cover
            raise RuntimeError(
                "Install `openai` to use the multimodal LLM provider: pip install openai"
            ) from e
        return OpenAI(base_url=self.base_url, api_key=self.api_key)

    def _content_block(self, input_path: str, source_kind: SourceKind) -> dict:
        """Build one OpenAI message content block for the input file."""
        if source_kind == SourceKind.TEXT:
            with open(input_path, "r", encoding="utf-8") as f:
                return {"type": "text", "text": f.read()}

        mime, _ = mimetypes.guess_type(input_path)
        mime = mime or "application/octet-stream"
        with open(input_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")

        if source_kind == SourceKind.IMAGE:
            return {
                "type": "image_url",
                "image_url": {"url": f"data:{mime};base64,{b64}"},
            }

        if source_kind in (SourceKind.AUDIO, SourceKind.VIDEO):
            fmt = os.path.splitext(input_path)[1].lstrip(".") or "wav"
            return {
                "type": "input_audio",
                "input_audio": {"data": b64, "format": fmt},
            }

        raise ValueError(f"Unsupported source kind for multimodal LLM: {source_kind}")

    def transcribe(
        self,
        input_path: str,
        source_kind: SourceKind,
        prompt: str,
        model: str,
        temperature: float = 0.2,
        workdir: str | None = None,
    ) -> Transcript:
        client = self._client()

        # B4: never send the raw video container — extract its audio track and
        # send that. When the caller passes a persistent workdir (the pipeline
        # does), the extracted wav lives there; otherwise use a scratch dir we
        # clean up ourselves.
        send_path = input_path
        send_kind = source_kind
        scratch: str | None = None
        if source_kind == SourceKind.VIDEO:
            from restudio.media.ffmpeg_ops import extract_audio

            if workdir is not None:
                os.makedirs(workdir, exist_ok=True)
                send_path = os.path.join(workdir, "multimodal_audio.wav")
            else:
                scratch = tempfile.mkdtemp(prefix="restudio_mm_")
                send_path = os.path.join(scratch, "audio.wav")
            extract_audio(input_path, send_path, sr=16000)
            send_kind = SourceKind.AUDIO

        try:
            content: list[dict] = [self._content_block(send_path, send_kind)]
            if prompt:
                content.insert(0, {"type": "text", "text": prompt})

            messages = [{"role": "user", "content": content}]
            resp = _with_retry(
                lambda: client.chat.completions.create(
                    model=model,
                    messages=messages,
                    temperature=temperature,
                )
            )
            raw = resp.choices[0].message.content or ""
            # Keep the ORIGINAL source kind so timing semantics survive.
            return _parse_multimodal_response(raw, source_kind)
        finally:
            if scratch is not None:
                shutil.rmtree(scratch, ignore_errors=True)
