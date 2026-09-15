"""Automatic translation-quality scoring node (C2).

An LLM-class T2T provider that SCORES the running transcript without changing
a single character of text. For each segment it asks the model for 0-5 scores
on fidelity (vs. the ``source_text`` stashed by the translate node), fluency,
and glossary-term consistency, plus a short list of concrete issues.

Results land in ``Segment.meta["quality_score"]`` (dict with the three scores
plus ``overall``) and ``Segment.meta["quality_issues"]`` so the proofreading UI
can badge them and sort lowest-first. Place this node AFTER the translate node
in the T2T chain; re-running it simply refreshes the scores.

For review-by-exception, missing/invalid model scores must fail closed: the node
writes an explicit 0-score sentinel rather than silently leaving the segment
unscored. The downstream review gate therefore routes the segment to a human.
"""

from __future__ import annotations

import json
from typing import ClassVar

from restudio.contracts.segment import Transcript
from restudio.interfaces._common import ParamSpec, ProgressFn
from restudio.media.llm import get_llm_adapter, repair_json_array
from restudio.providers.t2t.llm import _chunk_segments, _filter_glossary_for_chunk

_SCORE_KEYS = ("fidelity", "fluency", "term_consistency")


class QualityJudgeT2T:
    provider_id: ClassVar[str] = "quality_judge"

    @classmethod
    def param_schema(cls) -> list[ParamSpec]:
        return [
            ParamSpec(name="llm_backend", type="enum", default="auto",
                      choices=["auto", "openai", "mock"], label="LLM backend"),
            ParamSpec(name="model", type="str", default="deepseek-chat", label="LLM model"),
            ParamSpec(name="max_tokens_per_chunk", type="int", default=3500,
                      label="Max tokens per LLM chunk"),
            ParamSpec(name="max_output_tokens", type="int", default=1500,
                      label="Reserved output tokens per chunk"),
            ParamSpec(name="chunk_overlap", type="int", default=0,
                      label="Overlap segments between chunks"),
            ParamSpec(name="max_glossary_terms", type="int", default=200,
                      label="Max glossary terms injected per chunk"),
            ParamSpec(name="temperature", type="float", default=0.1, label="Temperature"),
            ParamSpec(name="prompt", type="prompt", default="",
                      label="Extra scoring instructions"),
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
        temperature = float(params.get("temperature", 0.1))
        max_tokens = int(params.get("max_tokens_per_chunk", 3500))
        max_output_tokens = int(params.get("max_output_tokens", 1500))
        input_budget = max(500, max_tokens - max_output_tokens)
        overlap = int(params.get("chunk_overlap", 0))
        max_glossary_terms = int(params.get("max_glossary_terms", 200))

        chunks = _chunk_segments(transcript.segments, input_budget, overlap, model=model)
        n_chunks = len(chunks)
        if n_chunks == 0:
            return transcript.model_copy(deep=True)

        scores_by_id: dict[str, dict] = {}
        for idx, chunk in enumerate(chunks):
            payload = [
                {
                    "id": s.id,
                    "text": s.text,
                    **({"source_text": s.meta["source_text"]} if s.meta.get("source_text") else {}),
                }
                for s in chunk
            ]

            parts = [self._base_prompt(prompt)]
            if glossary_terms:
                chunk_text = "\n".join(
                    s.text + "\n" + str(s.meta.get("source_text", "")) for s in chunk
                )
                relevant, _omitted = _filter_glossary_for_chunk(
                    glossary_terms, chunk_text, max_glossary_terms
                )
                if relevant:
                    rendered = "; ".join(f"{k} -> {v}" for k, v in relevant.items())
                    parts.append(
                        "Glossary the translation was supposed to use "
                        f"(source -> target): {rendered}."
                    )
            system = "\n".join(parts)

            user = (
                "Score each item. `text` is the translation to judge; `source_text` "
                "(when present) is the original it translates. Return ONLY a JSON array "
                'of objects {"id": "string", "fidelity": 0-5, "fluency": 0-5, '
                '"term_consistency": 0-5, "issues": ["short concrete issue", ...]}, '
                "same ids, same order. Whole numbers 0-5; empty issues list when fine.\n"
                + json.dumps(payload, ensure_ascii=False)
            )

            on_progress(f"quality judge: chunk {idx + 1}/{n_chunks}", idx / max(n_chunks, 1))
            items = repair_json_array(
                adapter.chat(system=system, user=user, model=model, temperature=temperature)
            )
            for item in items:
                if isinstance(item, dict) and "id" in item:
                    scores_by_id[item["id"]] = item

        on_progress("quality judge: writing scores", 0.95)

        out = transcript.model_copy(deep=True)
        for segment in out.segments:
            item = scores_by_id.get(segment.id)
            if item is None:
                self._mark_unscored(segment, "quality judge omitted this segment")
                continue

            scores: dict[str, float] = {}
            for key in _SCORE_KEYS:
                value = item.get(key)
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    scores[key] = max(0.0, min(5.0, float(value)))
            if len(scores) != len(_SCORE_KEYS):
                self._mark_unscored(segment, "quality judge returned incomplete scores")
                continue

            scores["overall"] = round(sum(scores.values()) / len(scores), 1)
            segment.meta["quality_score"] = scores
            segment.meta.pop("quality_score_incomplete", None)
            issues = item.get("issues")
            if isinstance(issues, list):
                segment.meta["quality_issues"] = [str(issue) for issue in issues][:10]
            else:
                segment.meta["quality_issues"] = []
            # NOTE: the text itself is NEVER touched — judging, not rewriting.

        on_progress("quality judge: done", 1.0)
        return out

    @staticmethod
    def _mark_unscored(segment, reason: str) -> None:
        segment.meta["quality_score"] = {
            "fidelity": 0.0,
            "fluency": 0.0,
            "term_consistency": 0.0,
            "overall": 0.0,
        }
        segment.meta["quality_score_incomplete"] = True
        segment.meta["quality_issues"] = [reason]

    @staticmethod
    def _base_prompt(prompt: str | None) -> str:
        return (
            "You are a strict translation-quality judge.\n"
            "- fidelity: does the translation preserve the meaning of source_text?\n"
            "- fluency: does it read naturally in the target language?\n"
            "- term_consistency: does it use the glossary terms exactly?\n"
            + (f"\nExtra instructions: {prompt}" if prompt else "")
        )
