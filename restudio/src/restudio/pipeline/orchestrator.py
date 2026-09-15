"""The fixed X2T -> T2T -> T2X execution spine.

Stages remain separate and persisted.  T2T is an ordered control-flow chain and
T2X is an independent parallel fan-out.  v0.3 strengthens two semantics without
changing that topology:

* review-by-exception can pause after quality-scoring nodes;
* project completion reflects current-run T2X outcomes instead of treating a
  surviving sibling output as proof that every requested output succeeded.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
import traceback
from typing import Awaitable, Callable

from restudio.contracts.pipeline import PipelineConfig, T2TNodeConfig, T2XOutputConfig
from restudio.contracts.segment import Transcript
from restudio.glossary.store import GlossaryStore
from restudio.pipeline.events import EventType, ProgressEvent, Stage
from restudio.pipeline.run_manager import RunCancelled
from restudio.projects.store import ProjectStore
from restudio.providers import registry

logger = logging.getLogger(__name__)

EmitFn = Callable[[ProgressEvent], Awaitable[None]]


async def _noop(_: ProgressEvent) -> None:
    return None


class Orchestrator:
    def __init__(self, projects: ProjectStore, glossaries: GlossaryStore, voices=None, vnext_store=None):
        self.projects = projects
        self.glossaries = glossaries
        self.voices = voices
        self.vnext_store = vnext_store

    async def run(
        self,
        config: PipelineConfig,
        emit: EmitFn = _noop,
        *,
        start_stage: Stage | None = None,
        resume_past_pause: bool = False,
        cancel_event: threading.Event | None = None,
    ) -> None:
        """Execute the pipeline from the appropriate persisted boundary."""
        run_log: list[dict] = []

        async def _emit(event: ProgressEvent) -> None:
            run_log.append(event.model_dump(mode="json"))
            await emit(event)

        def _check_cancel() -> None:
            if cancel_event is not None and cancel_event.is_set():
                raise RunCancelled()

        try:
            self.projects.update_status(config.project_id, "running")
            _check_cancel()
            order = [Stage.X2T, Stage.T2T, Stage.T2X]
            if resume_past_pause and self.projects.load_checkpoint(config.project_id, "t2t_review"):
                begin = Stage.T2T
            else:
                begin = start_stage or self._auto_resume_point(config)
            run_from = order.index(begin)

            if (
                config.input.path
                and config.x2t.provider != "mock"
                and run_from <= order.index(Stage.X2T)
                and not os.path.exists(config.input.path)
            ):
                raise FileNotFoundError(f"Input path does not exist: {config.input.path}")

            transcript: Transcript | None = None
            t2t_variants: dict[str, Transcript] | None = None

            if run_from <= order.index(Stage.X2T):
                _check_cancel()
                transcript = await self._run_x2t(config, _emit)
                self.projects.save_stage(config.project_id, Stage.X2T.value, transcript)
                if config.pause_after_x2t and not resume_past_pause:
                    self.projects.update_status(config.project_id, "paused")
                    await _emit(
                        ProgressEvent(
                            type=EventType.PAUSED,
                            stage=Stage.X2T,
                            message="Transcript ready — proofread, then continue.",
                        )
                    )
                    return
            else:
                transcript = self.projects.load_stage(config.project_id, Stage.X2T.value, Transcript)

            if run_from <= order.index(Stage.T2T):
                t2t_variants = await self._run_t2t(
                    config,
                    transcript,
                    _emit,
                    cancel_event,
                    resume_past_pause=resume_past_pause,
                )
                if t2t_variants is None:
                    return
                self.projects.save_stage_variants(config.project_id, Stage.T2T.value, t2t_variants)
            else:
                t2t_variants = self.projects.load_stage_variants(
                    config.project_id,
                    Stage.T2T.value,
                    Transcript,
                )

            _check_cancel()
            output_results = await self._run_t2x(config, t2t_variants, _emit)
            succeeded = [name for name, result in output_results.items() if result["status"] == "succeeded"]
            failed = [name for name, result in output_results.items() if result["status"] == "failed"]

            if failed and succeeded:
                self.projects.update_status(config.project_id, "partially_completed")
                await _emit(
                    ProgressEvent(
                        type=EventType.DONE,
                        message=f"Pipeline finished with failed outputs: {', '.join(failed)}",
                        data={"succeeded_outputs": succeeded, "failed_outputs": failed},
                    )
                )
            elif failed:
                self.projects.update_status(config.project_id, "failed")
                await _emit(
                    ProgressEvent(
                        type=EventType.ERROR,
                        message=f"Pipeline produced no successful requested outputs: {', '.join(failed)}",
                        data={"failed_outputs": failed},
                    )
                )
            else:
                self.projects.update_status(config.project_id, "completed")
                await _emit(
                    ProgressEvent(
                        type=EventType.DONE,
                        message="Pipeline finished.",
                        data={"succeeded_outputs": succeeded, "failed_outputs": []},
                    )
                )
        except RunCancelled:
            self.projects.update_status(config.project_id, "cancelled")
            await _emit(ProgressEvent(type=EventType.CANCELLED, message="Run cancelled."))
            raise
        except Exception as exc:
            self.projects.update_status(config.project_id, "failed")
            await _emit(ProgressEvent(type=EventType.ERROR, message=str(exc)))
            raise
        finally:
            self.projects.save_run_log(config.project_id, run_log)

    async def _run_x2t(self, config: PipelineConfig, emit: EmitFn) -> Transcript:
        await emit(
            ProgressEvent(
                type=EventType.STAGE_START,
                stage=Stage.X2T,
                message=f"X2T via {config.x2t.provider}",
            )
        )
        provider = registry.get_x2t(config.x2t.provider)
        progress = _bridge(emit, Stage.X2T)
        x2t_workdir = os.path.join(self.projects.workdir(config.project_id), "x2t")
        os.makedirs(x2t_workdir, exist_ok=True)
        transcript = await asyncio.to_thread(
            provider.transcribe,
            config.input.path,
            config.input.type,
            config.x2t.params,
            progress,
            workdir=x2t_workdir,
        )
        await emit(
            ProgressEvent(
                type=EventType.STAGE_DONE,
                stage=Stage.X2T,
                message=f"{len(transcript.segments)} segments",
            )
        )
        return transcript

    async def _run_t2t(
        self,
        config: PipelineConfig,
        transcript: Transcript,
        emit: EmitFn,
        cancel_event: threading.Event | None = None,
        *,
        resume_past_pause: bool = False,
    ) -> dict[str, Transcript] | None:
        await emit(ProgressEvent(type=EventType.STAGE_START, stage=Stage.T2T))

        enabled_nodes = config.enabled_t2t()
        variants: dict[str, Transcript] = {"default": transcript}
        start_index = 0
        checkpoint = self.projects.load_checkpoint(config.project_id, "t2t_review")
        if resume_past_pause and checkpoint:
            start_index = int(checkpoint.get("next_index", 0))
            raw_variants = checkpoint.get("variants") or {}
            variants = {
                name: Transcript.model_validate(data)
                for name, data in raw_variants.items()
            } or variants

        for node_index, node in enumerate(enabled_nodes[start_index:], start=start_index):
            if cancel_event is not None and cancel_event.is_set():
                raise RunCancelled()

            if node.merge_from:
                variants = self._merge_variants(variants, node.merge_from, node.id)
                await emit(
                    ProgressEvent(
                        type=EventType.STAGE_DONE,
                        stage=Stage.T2T,
                        node_id=node.id,
                        message=f"Merged {node.merge_from} into default",
                    )
                )
                continue

            if node.fork_to:
                variants = self._fork_variants(variants, node.fork_to, node.id)
                await emit(
                    ProgressEvent(
                        type=EventType.STAGE_DONE,
                        stage=Stage.T2T,
                        node_id=node.id,
                        message=f"Forked into {node.fork_to}",
                    )
                )
                if node.provider == "control":
                    continue

            provider = registry.get_t2t(node.provider)
            node_prompt = node.prompt
            node_params = node.params

            async def _run_one(variant_name: str, variant: Transcript) -> tuple[str, Transcript]:
                provider_input = variant.model_copy(deep=True)
                if variant_name != "default":
                    provider_input.meta["_variant"] = variant_name

                variant_lang = node_params.get("target_lang") or (
                    variant_name if variant_name != "default" else None
                )
                terms = (
                    self.glossaries.get_terms(config.glossary_id, variant_lang)
                    if config.glossary_id
                    else None
                )
                result = await asyncio.to_thread(
                    provider.process,
                    provider_input,
                    node_prompt,
                    node_params,
                    terms,
                    _bridge(emit, Stage.T2T, f"{node.id}:{variant_name}"),
                )
                if variant_name != "default" and "_variant" not in result.meta:
                    result.meta["_variant"] = variant_name
                return variant_name, result

            results = await asyncio.gather(
                *(_run_one(name, variant) for name, variant in variants.items())
            )
            variants = dict(results)

            exception_review, review_details = _quality_review_required(node, variants)
            review_required = node.review or exception_review
            if review_required:
                self.projects.save_stage_variants(config.project_id, Stage.T2T.value, variants)
                self.projects.save_checkpoint(
                    config.project_id,
                    "t2t_review",
                    {
                        "node_id": node.id,
                        "next_index": node_index + 1,
                        "variants": {
                            name: variant.model_dump(mode="json")
                            for name, variant in variants.items()
                        },
                    },
                )
                self.projects.update_status(config.project_id, "paused")
                if self.vnext_store is not None:
                    from uuid import uuid4

                    from restudio.contracts.vnext import ReviewCase

                    reason = "human_approval" if node.review else "quality_exception"
                    case = ReviewCase(
                        id=f"review_{uuid4().hex[:12]}",
                        project_id=config.project_id,
                        kind="t2t_node",
                        title=f"Review T2T node: {node.id}",
                        details={
                            "node_id": node.id,
                            "variant_count": len(variants),
                            "reason": reason,
                            **review_details,
                        },
                    )
                    self.vnext_store.put_review(case)
                await emit(
                    ProgressEvent(
                        type=EventType.REVIEW_REQUIRED,
                        stage=Stage.T2T,
                        node_id=node.id,
                        message=f"Node '{node.id}' requires review ({len(variants)} variants).",
                        data=review_details,
                    )
                )
                return None

            await emit(
                ProgressEvent(
                    type=EventType.STAGE_DONE,
                    stage=Stage.T2T,
                    node_id=node.id,
                    message=f"Node '{node.id}' processed {len(variants)} variant(s)",
                    data=({"stats": stats} if (stats := _aggregate_llm_stats(variants)) else {}),
                )
            )

        self.projects.clear_checkpoint(config.project_id, "t2t_review")
        return variants

    async def _run_t2x(
        self,
        config: PipelineConfig,
        t2t_variants: dict[str, Transcript],
        emit: EmitFn,
    ) -> dict[str, dict]:
        await emit(ProgressEvent(type=EventType.STAGE_START, stage=Stage.T2X))
        base_workdir = self.projects.workdir(config.project_id)
        outputs = config.enabled_t2x()
        self.projects.prepare_output_run(config.project_id, [output.format for output in outputs])

        async def one(output: T2XOutputConfig) -> tuple[str, dict]:
            provider_id = output.provider or output.format
            try:
                provider = registry.get_t2x(provider_id)
                progress = _bridge(emit, Stage.T2X, output.format)

                variant_name = output.variant or "default"
                if variant_name not in t2t_variants:
                    if len(t2t_variants) == 1:
                        transcript = next(iter(t2t_variants.values()))
                    else:
                        raise KeyError(
                            f"T2X output '{output.format}' wants variant '{variant_name}' "
                            f"but available variants are {sorted(t2t_variants)}"
                        )
                else:
                    transcript = t2t_variants[variant_name]

                params = dict(output.params)
                if output.target_lang:
                    params.setdefault("target_lang", output.target_lang)
                if output.variant:
                    params.setdefault("variant", output.variant)

                voice_id = params.get("voice_id")
                if voice_id and self.voices is not None:
                    voice = self.voices.get(voice_id)
                    if voice is not None:
                        params["_voice_ref_audio"] = voice.ref_audio_path
                        params["_voice_ref_text"] = voice.ref_text
                    else:
                        await emit(
                            ProgressEvent(
                                type=EventType.PROGRESS,
                                stage=Stage.T2X,
                                node_id=output.format,
                                message=(
                                    f"WARNING: voice asset '{voice_id}' not found; "
                                    "falling back to provider defaults."
                                ),
                            )
                        )

                workdir = os.path.join(base_workdir, output.format)
                os.makedirs(workdir, exist_ok=True)
                artifact = await asyncio.to_thread(
                    provider.generate,
                    transcript,
                    config.input.path,
                    output.prompt,
                    params,
                    workdir,
                    progress,
                )
                self.projects.save_artifact(config.project_id, output.format, artifact)
                self.projects.save_output_result(
                    config.project_id,
                    output.format,
                    status="succeeded",
                    provider=provider_id,
                    artifact=artifact,
                )
                await emit(
                    ProgressEvent(
                        type=EventType.OUTPUT_READY,
                        stage=Stage.T2X,
                        node_id=output.format,
                        data={"artifact": artifact},
                    )
                )
                return output.format, {
                    "status": "succeeded",
                    "provider": provider_id,
                    "artifact": artifact,
                }
            except Exception as exc:
                self.projects.save_output_result(
                    config.project_id,
                    output.format,
                    status="failed",
                    provider=provider_id,
                    error_type=type(exc).__name__,
                    error=str(exc),
                )
                await emit(
                    ProgressEvent(
                        type=EventType.ERROR,
                        stage=Stage.T2X,
                        node_id=output.format,
                        message=str(exc),
                        data={
                            "error_type": type(exc).__name__,
                            "traceback": traceback.format_exc(),
                            "provider": provider_id,
                        },
                    )
                )
                return output.format, {
                    "status": "failed",
                    "provider": provider_id,
                    "artifact": None,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                }

        pairs = await asyncio.gather(*(one(output) for output in outputs))
        result_map = dict(pairs)
        await emit(
            ProgressEvent(
                type=EventType.STAGE_DONE,
                stage=Stage.T2X,
                data={
                    "succeeded": [name for name, result in result_map.items() if result["status"] == "succeeded"],
                    "failed": [name for name, result in result_map.items() if result["status"] == "failed"],
                },
            )
        )
        return result_map

    @staticmethod
    def _fork_variants(
        variants: dict[str, Transcript],
        fork_to: list[str],
        node_id: str,
    ) -> dict[str, Transcript]:
        out: dict[str, Transcript] = {}
        for source_name, source_variant in variants.items():
            for target_name in fork_to:
                copy = source_variant.model_copy(deep=True)
                copy.meta["_variant"] = target_name
                copy.meta["_fork_from"] = source_name
                key = target_name if len(variants) == 1 else f"{source_name}_{target_name}"
                out[key] = copy
        if len(variants) == 1:
            return {name: out[name] for name in fork_to}
        return out

    @staticmethod
    def _merge_variants(
        variants: dict[str, Transcript],
        merge_from: list[str],
        node_id: str,
    ) -> dict[str, Transcript]:
        missing = [variant for variant in merge_from if variant not in variants]
        if missing:
            raise KeyError(f"Merge node '{node_id}' missing variants: {missing}")

        base = variants[merge_from[0]].model_copy(deep=True)
        base.meta.pop("_variant", None)
        base.meta["_merge_from"] = list(merge_from)

        for variant_name in merge_from:
            variant = variants[variant_name]
            if len(base.segments) != len(variant.segments):
                raise ValueError(
                    f"Merge node '{node_id}': segment counts do not align "
                    f"({len(base.segments)} vs {len(variant.segments)})"
                )
            for base_segment, variant_segment in zip(base.segments, variant.segments):
                if base_segment.id != variant_segment.id:
                    raise ValueError(
                        f"Merge node '{node_id}': segment ids do not align "
                        f"({base_segment.id} vs {variant_segment.id})"
                    )
                base_segment.set_variant_text(
                    variant_name,
                    variant_segment.variant_text(variant_name),
                )

        return {"default": base}

    def _auto_resume_point(self, config: PipelineConfig) -> Stage:
        if not self.projects.has_stage(config.project_id, Stage.X2T.value):
            return Stage.X2T
        if not self.projects.has_stage(config.project_id, Stage.T2T.value):
            return Stage.T2T
        return Stage.T2X


def _quality_review_required(
    node: T2TNodeConfig,
    variants: dict[str, Transcript],
) -> tuple[bool, dict]:
    """Evaluate the exception-review threshold against provider quality metadata."""
    threshold = node.review_if_quality_below
    if threshold is None:
        return False, {}

    scored: list[tuple[str, str, float]] = []
    for variant_name, transcript in variants.items():
        for segment in transcript.segments:
            quality = segment.meta.get("quality_score")
            overall = quality.get("overall") if isinstance(quality, dict) else None
            if isinstance(overall, (int, float)) and not isinstance(overall, bool):
                scored.append((variant_name, segment.id, float(overall)))

    if not scored:
        return True, {
            "threshold": threshold,
            "reason": "quality_score_missing",
            "scored_segments": 0,
        }

    failures = [item for item in scored if item[2] < threshold]
    worst = min(item[2] for item in scored)
    return bool(failures), {
        "threshold": threshold,
        "reason": "quality_below_threshold" if failures else "quality_pass",
        "scored_segments": len(scored),
        "failing_segments": [
            {"variant": variant, "segment_id": segment_id, "score": score}
            for variant, segment_id, score in failures[:50]
        ],
        "worst_score": worst,
    }


def _aggregate_llm_stats(variants: dict[str, Transcript]) -> dict[str, int] | None:
    total: dict[str, int] = {}
    for variant in variants.values():
        stats = variant.meta.get("_stats_llm")
        if not isinstance(stats, dict):
            continue
        for key, value in stats.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                total[key] = total.get(key, 0) + int(value)
    return total or None


def _bridge(emit: EmitFn, stage: Stage, node_id: str | None = None):
    """Adapt a sync provider's progress callback onto the async event channel."""
    loop = asyncio.get_running_loop()

    def progress(message: str, fraction: float) -> None:
        try:
            loop.call_soon_threadsafe(
                lambda: asyncio.create_task(
                    emit(
                        ProgressEvent(
                            type=EventType.PROGRESS,
                            stage=stage,
                            node_id=node_id,
                            message=message,
                            fraction=fraction,
                        )
                    )
                )
            )
        except Exception:  # pragma: no cover
            logger.warning("progress bridge dropped an event", exc_info=True)

    return progress
