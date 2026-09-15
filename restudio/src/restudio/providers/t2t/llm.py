"""LLM T2T provider (the workhorse prompt-driven node).

This single provider covers MANY logical nodes (scrub / glossary-extract / translate
/ summarize / rewrite). What it DOES is determined entirely by `prompt`. That is the
architecture's core leverage — new capability = new prompt, not new code.

Built in:
  - Glossary injection: glossary_terms are rendered into the system prompt so the
    model is forced to use agreed translations (QUALITY infrastructure, F2.4).
  - Duration constraint: when params["duration_constraint"] and a segment has timing,
    its duration is passed to the model so output length fits the timeline (F2.3).
  - source_text stashing: before replacing text, the original is kept in
    Segment.meta["source_text"] so bilingual subtitles can show both languages.
  - Long-input chunking: segments are grouped into token-budgeted chunks with a
    small overlap and previous-chunk context is carried forward for consistency.
  - Refine pass (D5): optional second LLM round that polishes the draft for
    fluency without changing meaning, glossary terms, or length.

The actual LLM call goes through the media/llm.py abstraction layer so the backend
(OpenAI-compatible endpoint, mock, etc.) is swappable without changing this file.
"""

from __future__ import annotations

import json
from typing import ClassVar
try:
    import tiktoken
except Exception:  # pragma: no cover
    tiktoken = None

from restudio.contracts.segment import Segment, Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn
from restudio.media.llm import get_llm_adapter, repair_json_array


class LLMT2T:
    provider_id: ClassVar[str] = "llm"

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        return [
            ParamSpec(name="llm_backend", type="enum", default="auto",
                      choices=["auto", "openai", "mock"], label="LLM backend"),
            ParamSpec(name="model", type="str", default="deepseek-chat", label="LLM model"),
            ParamSpec(name="target_lang", type="str", default="zh-CN", label="Target language"),
            ParamSpec(name="duration_constraint", type="bool", default=False,
                      label="Constrain length to timeline"),
            ParamSpec(name="emit_emotion", type="bool", default=False,
                      label="Emit emotion label per segment"),
            ParamSpec(name="max_tokens_per_chunk", type="int", default=3500,
                      label="Max tokens per LLM chunk"),
            ParamSpec(name="max_output_tokens", type="int", default=2000,
                      label="Reserved output tokens per chunk"),
            ParamSpec(name="chunk_overlap", type="int", default=1,
                      label="Overlap segments between chunks"),
            ParamSpec(name="max_glossary_terms", type="int", default=200,
                      label="Max glossary terms injected per chunk"),
            ParamSpec(name="refine", type="bool", default=False,
                      label="Second polishing pass (fluency, same meaning)"),
            ParamSpec(name="temperature", type="float", default=0.3, label="Temperature"),
            ParamSpec(name="prompt", type="prompt", default="", label="Instruction"),
        ]

    def process(
        self,
        transcript: Transcript,
        prompt: str | None,
        params: dict,
        glossary_terms: dict[str, str] | None,
        on_progress: ProgressFn,
    ) -> Transcript:
        adapter = get_llm_adapter(params.get("llm_backend", "auto"))
        model = params.get("model", "deepseek-chat")
        temperature = float(params.get("temperature", 0.3))
        constrain = bool(params.get("duration_constraint", False))
        emit_emotion = bool(params.get("emit_emotion", False))
        max_tokens = int(params.get("max_tokens_per_chunk", 3500))
        max_output_tokens = int(params.get("max_output_tokens", 2000))
        # Reserve headroom for the model's RESPONSE (a JSON array of translated
        # text is often longer than the source). The chunk budget covers the
        # input payload only (B2).
        input_budget = max(500, max_tokens - max_output_tokens)
        overlap = int(params.get("chunk_overlap", 1))
        max_glossary_terms = int(params.get("max_glossary_terms", 200))
        refine = bool(params.get("refine", False))

        # If the orchestrator tagged this transcript with a variant branch,
        # store translated text under that variant key instead of overwriting
        # the canonical text. This lets a later merge node collect all variants.
        variant = transcript.meta.get("_variant")
        # Fork variants are named after their target language ('my', 'th', ...);
        # an explicit target_lang param still wins. Without either, the prompt's
        # default instruction applies.
        target_lang = params.get("target_lang") or variant

        base_system = self._system_prompt(
            prompt, params, None, emit_emotion=emit_emotion, target_lang=target_lang
        )
        shape = '{"id": "string", "text": "string"'
        if emit_emotion:
            shape += ', "emotion": "one of neutral|excited|calm|emphatic"'
        shape += "}"

        chunks = _chunk_segments(transcript.segments, input_budget, overlap, model=model)
        n_chunks = len(chunks)
        if n_chunks == 0:
            return transcript.model_copy(deep=True)

        translated_by_id: dict[str, dict] = {}
        previous_context: list[dict] = []

        for idx, chunk in enumerate(chunks):
            payload = [
                {
                    "id": s.id,
                    "text": s.text,
                    **({"max_ms": s.duration_ms} if (constrain and s.duration_ms) else {}),
                }
                for s in chunk
            ]

            parts = [base_system]
            # C1: inject only the glossary terms RELEVANT TO THIS CHUNK. A global
            # glossary dumped into every chunk wastes context and confuses the
            # model with terms that never appear.
            relevant: dict[str, str] = {}
            if glossary_terms:
                chunk_text = "\n".join(s.text for s in chunk)
                relevant, omitted = _filter_glossary_for_chunk(
                    glossary_terms, chunk_text, max_glossary_terms
                )
                if relevant:
                    rendered = "; ".join(f"{k} -> {v}" for k, v in relevant.items())
                    line = (
                        "MANDATORY glossary — always use exactly these target terms for "
                        f"these source terms: {rendered}."
                    )
                    if omitted:
                        line += f" ({omitted} more matched terms omitted for length.)"
                    parts.append(line)
            if previous_context:
                parts.append(
                    "Context from the immediately preceding chunk (for consistency):\n"
                    + json.dumps(previous_context, ensure_ascii=False)
                )
            system = "\n".join(parts)

            user = (
                "Process each item's `text` per the instructions. "
                f"Return ONLY a JSON array of objects {shape}, same ids, same order.\n"
                + json.dumps(payload, ensure_ascii=False)
            )

            on_progress(f"llm t2t: chunk {idx + 1}/{n_chunks}", idx / max(n_chunks, 1))
            text = adapter.chat(
                system=system,
                user=user,
                model=model,
                temperature=temperature,
            )
            items = _parse_json_array(text)

            # D5: optional SECOND pass — polish the draft for fluency without
            # changing meaning, glossary terms, or length. Drafts missing from
            # the refined output are kept as-is (never lose a translation).
            if refine:
                draft_by_id = {it["id"]: it for it in items if "id" in it and "text" in it}
                refine_payload = [
                    {
                        "id": s.id,
                        "source": s.text,
                        "text": draft_by_id[s.id]["text"],
                        **({"max_ms": s.duration_ms} if (constrain and s.duration_ms) else {}),
                    }
                    for s in chunk
                    if s.id in draft_by_id
                ]
                if refine_payload:
                    refine_parts = [self._refine_prompt(target_lang, constrain, emit_emotion)]
                    if relevant:
                        rendered = "; ".join(f"{k} -> {v}" for k, v in relevant.items())
                        refine_parts.append(
                            "MANDATORY glossary — these target terms must stay exactly as-is: "
                            f"{rendered}."
                        )
                    refine_user = (
                        "Polish each item's `text` (a draft translation of `source`). "
                        f"Return ONLY a JSON array of objects {shape}, same ids, same order.\n"
                        + json.dumps(refine_payload, ensure_ascii=False)
                    )
                    on_progress(
                        f"llm t2t: refine chunk {idx + 1}/{n_chunks}",
                        (idx + 0.5) / max(n_chunks, 1),
                    )
                    refined = _parse_json_array(adapter.chat(
                        system="\n".join(refine_parts),
                        user=refine_user,
                        model=model,
                        temperature=temperature,
                    ))
                    refined_ids = {it["id"] for it in refined if "id" in it and "text" in it}
                    items = [it for it in refined if "id" in it and "text" in it] + [
                        it for it in items if it.get("id") not in refined_ids
                    ]

            # Prefer later chunk's translation for overlap segments.
            for it in items:
                if "id" in it and "text" in it:
                    translated_by_id[it["id"]] = it

            # Carry this chunk's results as context for the next one.
            previous_context = [{"id": it["id"], "text": it["text"]} for it in items if "id" in it and "text" in it]

        on_progress("llm t2t: parsing", 0.9)

        out = transcript.model_copy(deep=True)
        new_segs: list[Segment] = []
        for s in out.segments:
            item = translated_by_id.get(s.id)
            if item is None:
                new_segs.append(s)
                continue
            # Stash original text so downstream bilingual outputs can show source+target.
            s.meta["source_text"] = s.text
            if variant:
                s.set_variant_text(variant, item["text"])
            else:
                s.text = item["text"]
            if emit_emotion and "emotion" in item:
                s.meta["emotion"] = item["emotion"]
            new_segs.append(s)
        out.segments = new_segs

        # D6: post-translation length sanity check for timed sources — a line
        # that cannot be spoken inside its slot will break dubbing/subtitles.
        if out.is_timed:
            flagged = _flag_length_overflow(out.segments, target_lang, variant)
            if flagged:
                on_progress(
                    f"WARNING: {flagged} segment(s) may not fit their time slots "
                    "(see meta['length_overflow']); consider duration_constraint.",
                    1.0,
                )

        # D7: record what this node spent so the orchestrator/UI can show cost.
        # Only adapters that track usage contribute (the mock spine does not).
        usage = getattr(adapter, "usage", None)
        if usage:
            out.meta["_stats_llm"] = dict(usage)

        on_progress("llm t2t: done", 1.0)
        return out

    @staticmethod
    def _system_prompt(
        prompt: str | None,
        params: dict,
        glossary_terms: dict[str, str] | None,
        *,
        emit_emotion: bool,
        target_lang: str | None = None,
    ) -> str:
        parts = [prompt or "Translate the text faithfully and naturally."]
        if target_lang:
            parts.append(f"Target language: {target_lang}.")
        if params.get("duration_constraint"):
            parts.append(
                "Some items include `max_ms` (spoken-time budget in ms). For those, make the "
                "output read within that budget: paraphrase/shorten if too long, add natural "
                "connectives if too short. Length matters more than literal fidelity."
            )
        if emit_emotion:
            parts.append(
                "Also emit an `emotion` label per item from the closed set: "
                "neutral, excited, calm, emphatic. Pick the one that best matches delivery."
            )
        if glossary_terms:
            rendered = "; ".join(f"{k} -> {v}" for k, v in glossary_terms.items())
            parts.append(
                "MANDATORY glossary — always use exactly these target terms for these source "
                f"terms: {rendered}."
            )
        return "\n".join(parts)

    @staticmethod
    def _refine_prompt(target_lang: str | None, constrain: bool, emit_emotion: bool) -> str:
        """D5: editor instructions for the second polishing pass."""
        parts = [
            "You are an expert translation editor. Polish each draft translation for "
            "fluency, naturalness and readability."
        ]
        if target_lang:
            parts.append(f"Target language: {target_lang}.")
        parts.append(
            "HARD RULES: preserve the meaning EXACTLY (do not add, drop or reorder "
            "information); keep every sentence roughly as long as the draft (no "
            "summarizing, no padding)."
        )
        if constrain:
            parts.append(
                "Items include `max_ms` (spoken-time budget): the polished text must "
                "still fit it — prefer tightening over expanding."
            )
        if emit_emotion:
            parts.append("Keep each item's `emotion` label unchanged.")
        return "\n".join(parts)


def _filter_glossary_for_chunk(
    terms: dict[str, str], chunk_text: str, cap: int
) -> tuple[dict[str, str], int]:
    """Keep only glossary entries whose source term appears in this chunk.

    Case-insensitive substring match. Returns (relevant terms, number of extra
    matches dropped by ``cap``). Filtering per chunk (C1) keeps the injected
    glossary small and relevant instead of dumping the whole glossary into
    every prompt.
    """
    lowered = chunk_text.lower()
    hits = {k: v for k, v in terms.items() if k and k.lower() in lowered}
    if len(hits) <= cap:
        return hits, 0
    kept = dict(list(hits.items())[:cap])
    return kept, len(hits) - cap


# D6: speaking-rate heuristics (characters per second) for the target script.
# CJK syllables carry more information per character than latin letters, so
# their sustainable char rate is much lower.
_CHARS_PER_SECOND = {"zh": 4.5, "ja": 4.5, "ko": 4.0}
_LATIN_CHARS_PER_SECOND = 15.0


def _flag_length_overflow(
    segments: list[Segment], target_lang: str | None, variant: str | None = None
) -> int:
    """Flag timed segments whose translated text likely won't fit the time slot.

    Estimates spoken duration of the OUTPUT text from its length and a
    script-specific chars/second heuristic, then compares with the segment's
    ``end_ms - start_ms`` slot. Offenders get
    ``meta["length_overflow"] = {"est_ms": ..., "slot_ms": ...}``.
    Returns the number of flagged segments. Diagnostics only (D6) — never
    alters text; the proofreading UI surfaces it and the dubbing stage can
    still time-stretch within its limits.
    """
    lang = (target_lang or "").split("-")[0].lower()
    cps = _CHARS_PER_SECOND.get(lang, _LATIN_CHARS_PER_SECOND)

    flagged = 0
    for seg in segments:
        if seg.start_ms is None or seg.end_ms is None:
            continue
        slot_ms = seg.end_ms - seg.start_ms
        if slot_ms <= 0:
            continue
        est_ms = int(len(seg.variant_text(variant)) / cps * 1000)
        if est_ms > slot_ms:
            seg.meta["length_overflow"] = {"est_ms": est_ms, "slot_ms": slot_ms}
            flagged += 1
    return flagged


def _estimate_tokens(text: str, model: str | None = None) -> int:
    """Estimate token count.

    Prefers tiktoken when available. Otherwise falls back to a script-aware
    heuristic (B2): CJK characters tokenize at roughly 1 token/char with modern
    tokenizers, while latin-ish text averages ~4 chars/token. The old len//3
    heuristic badly underestimated CJK-heavy content.
    """
    if tiktoken is not None:
        try:
            enc = tiktoken.encoding_for_model(model or "gpt-3.5-turbo")
            return len(enc.encode(text))
        except Exception:
            pass
    cjk = sum(1 for ch in text if _is_cjk(ch))
    rest = len(text) - cjk
    return max(cjk + rest // 4, 1)


def _is_cjk(ch: str) -> bool:
    code = ord(ch)
    return (
        0x4E00 <= code <= 0x9FFF      # CJK unified ideographs
        or 0x3400 <= code <= 0x4DBF   # CJK extension A
        or 0x3040 <= code <= 0x30FF   # Japanese kana
        or 0xAC00 <= code <= 0xD7AF   # Hangul syllables
        or 0xFF00 <= code <= 0xFFEF   # fullwidth forms
    )


def _chunk_segments(segments: list[Segment], max_tokens: int, overlap: int, model: str | None = None) -> list[list[Segment]]:
    """Group segments into token-budgeted chunks with overlap."""
    if not segments:
        return []

    chunks: list[list[Segment]] = []
    current: list[Segment] = []
    current_tokens = 0

    def estimate(seg: Segment) -> int:
        return _estimate_tokens(seg.text, model)

    for seg in segments:
        seg_tokens = estimate(seg)
        if current and current_tokens + seg_tokens > max_tokens:
            chunks.append(current)
            # Start next chunk with overlap from the end of the previous chunk.
            current = current[-overlap:] if overlap > 0 else []
            current_tokens = sum(estimate(s) for s in current)
        current.append(seg)
        current_tokens += seg_tokens

    if current:
        chunks.append(current)

    return chunks


def _parse_json_array(text: str) -> list[dict]:
    """Parse the LLM response into a JSON array, with best-effort repair."""
    return repair_json_array(text)
