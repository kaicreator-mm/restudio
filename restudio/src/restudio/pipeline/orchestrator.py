"""The pipeline orchestrator — the spine.

DESIGN LOCKS (see CLAUDE.md / ARCHITECTURE.md):

  * STAGES ARE SEPARATE, NOT WELDED. x2t -> persist -> t2t -> persist -> t2x.
    Each stage's output is saved (ProjectStore) so we can: resume after a crash,
    re-run ONE stage, and PAUSE for human review without losing work. Do NOT
    collapse this into one straight-line function.
  * INTER-STAGE PAYLOAD IS A Transcript (text + optional structured metadata).
  * T2T IS A CONTROL-FLOW CHAIN. The ordered list of nodes may contain
    fork/merge steps that create or collapse named Transcript variants. Within
    a fork, variants execute in parallel.
  * T2X IS PARALLEL FAN-OUT. Independent outputs run concurrently; one failing
    does not abort the others.
  * CHANGE CONFIG, NOT TOPOLOGY. This file reads config; it never lets a request
    rewire the 3-stage shape.

Providers may be heavy/sync (model inference). We run them off the event loop with
asyncio.to_thread so the WebSocket stays responsive.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
import traceback
from typing import Awaitable, Callable

from restudio.contracts.pipeline import PipelineConfig, T2XOutputConfig
from restudio.contracts.segment import Transcript
from restudio.glossary.store import GlossaryStore
from restudio.pipeline.events import EventType, ProgressEvent, Stage
from restudio.pipeline.run_manager import RunCancelled
from restudio.projects.store import ProjectStore
from restudio.providers import registry

logger = logging.getLogger(__name__)

EmitFn = Callable[[ProgressEvent], Awaitable[None]]


async def _noop(_: ProgressEvent) -> None:  # default sink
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
        """Execute the pipeline.

        - start_stage: if given, skip earlier stages and reuse their saved output
          (single-stage re-run, F6.3). If None, auto-resume from the first stage
          whose output isn't saved yet (F6.2).
        - resume_past_pause: continue through the post-X2T human-review pause.
        - cancel_event (B3): cooperative cancellation, checked at stage and T2T
          node boundaries. A long-running provider call is NOT interrupted
          mid-inference; the run stops at the next boundary.
        """
        run_log: list[dict] = []

        async def _emit(ev: ProgressEvent) -> None:
            run_log.append(ev.model_dump(mode="json"))
            await emit(ev)

        def _check_cancel() -> None:
            if cancel_event is not None and cancel_event.is_set():
                raise RunCancelled()

        try:
            self.projects.update_status(config.project_id, "running")
            _check_cancel()
            order = [Stage.X2T, Stage.T2T, Stage.T2X]
            # A persisted T2T review checkpoint takes precedence over the normal
            # auto-resume heuristic because stage_t2t.json intentionally exists
            # so the review UI can display/edit the reviewed output.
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

            # ---- Stage 1: X2T (multimodal convergence) ----
            if run_from <= order.index(Stage.X2T):
                _check_cancel()
                transcript = await self._run_x2t(config, _emit)
                self.projects.save_stage(config.project_id, Stage.X2T.value, transcript)
                if config.pause_after_x2t and not resume_past_pause:
                    # B3: mark the project paused so the UI / attach can find it.
                    self.projects.update_status(config.project_id, "paused")
                    await _emit(ProgressEvent(
                        type=EventType.PAUSED, stage=Stage.X2T,
                        message="Transcript ready — proofread, then continue.",
                    ))
                    return
            else:
                transcript = self.projects.load_stage(config.project_id, Stage.X2T.value, Transcript)

            # ---- Stage 2: T2T (chain with optional fork/merge) ----
            if run_from <= order.index(Stage.T2T):
                t2t_variants = await self._run_t2t(
                    config, transcript, _emit, cancel_event, resume_past_pause=resume_past_pause
                )
                if t2t_variants is None:
                    return  # paused for review
                self.projects.save_stage_variants(
                    config.project_id, Stage.T2T.value, t2t_variants
                )
            else:
                t2t_variants = self.projects.load_stage_variants(
                    config.project_id, Stage.T2T.value, Transcript
                )

            # ---- Stage 3: T2X (parallel fan-out, variant-aware) ----
            _check_cancel()
            await self._run_t2x(config, t2t_variants, _emit)

            self.projects.update_status(config.project_id, "completed")
            await _emit(ProgressEvent(type=EventType.DONE, message="Pipeline finished."))
        except RunCancelled:
            self.projects.update_status(config.project_id, "cancelled")
            await _emit(ProgressEvent(type=EventType.CANCELLED, message="Run cancelled."))
            raise
        except Exception as exc:  # surface, don't swallow
            self.projects.update_status(config.project_id, "failed")
            await _emit(ProgressEvent(type=EventType.ERROR, message=str(exc)))
            raise
        finally:
            self.projects.save_run_log(config.project_id, run_log)

    # ------------------------------------------------------------------ stages

    async def _run_x2t(self, config: PipelineConfig, emit: EmitFn) -> Transcript:
        await emit(ProgressEvent(type=EventType.STAGE_START, stage=Stage.X2T,
                                 message=f"X2T via {config.x2t.provider}"))
        provider = registry.get_x2t(config.x2t.provider)
        progress = _bridge(emit, Stage.X2T)
        # Persistent, project-owned workdir: X2T may leave artifacts here that
        # downstream stages need (e.g. the separated accompaniment for BGM
        # re-mixing in T2X). Must NOT be cleaned up by the provider.
        x2t_workdir = os.path.join(self.projects.workdir(config.project_id), "x2t")
        os.makedirs(x2t_workdir, exist_ok=True)
        transcript = await asyncio.to_thread(
            provider.transcribe, config.input.path, config.input.type, config.x2t.params,
            progress, workdir=x2t_workdir,
        )
        await emit(ProgressEvent(type=EventType.STAGE_DONE, stage=Stage.X2T,
                                 message=f"{len(transcript.segments)} segments"))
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
                name: Transcript.model_validate(data) for name, data in raw_variants.items()
            } or variants

        for node_index, node in enumerate(enabled_nodes[start_index:], start=start_index):  # CHAIN — order matters
            # B3: cancellation boundary before every node.
            if cancel_event is not None and cancel_event.is_set():
                raise RunCancelled()
            if node.merge_from:
                variants = self._merge_variants(variants, node.merge_from, node.id)
                await emit(ProgressEvent(
                    type=EventType.STAGE_DONE, stage=Stage.T2T, node_id=node.id,
                    message=f"Merged {node.merge_from} into default",
                ))
                continue

            if node.fork_to:
                variants = self._fork_variants(variants, node.fork_to, node.id)
                await emit(ProgressEvent(
                    type=EventType.STAGE_DONE, stage=Stage.T2T, node_id=node.id,
                    message=f"Forked into {node.fork_to}",
                ))
                # A fork node may also carry a provider that pre-processes before
                # the split. If not, continue to the next chain node.
                if node.provider == "control":
                    continue

            # Run this node over all current variants in parallel.
            provider = registry.get_t2t(node.provider)
            node_prompt = node.prompt
            node_params = node.params


            async def _run_one(variant_name: str, var: Transcript) -> tuple[str, Transcript]:
                var_meta = var.model_copy(deep=True)
                # Only tag non-default variants; default variant keeps canonical text.
                if variant_name != "default":
                    var_meta.meta["_variant"] = variant_name
                # Per-variant glossary: fork variants are named after their target
                # language ('my', 'th', ...); node params may pin target_lang too.
                # Language-specific terms override language-neutral ones.
                variant_lang = node_params.get("target_lang") or (
                    variant_name if variant_name != "default" else None
                )
                terms = (
                    self.glossaries.get_terms(config.glossary_id, variant_lang)
                    if config.glossary_id
                    else None
                )
                result = await asyncio.to_thread(
                    provider.process, var_meta, node_prompt, node_params, terms,
                    _bridge(emit, Stage.T2T, f"{node.id}:{variant_name}"),
                )
                # Ensure the variant tag survives through the provider.
                if variant_name != "default" and "_variant" not in result.meta:
                    result.meta["_variant"] = variant_name
                return variant_name, result

            results = await asyncio.gather(*(_run_one(name, var) for name, var in variants.items()))
            variants = dict(results)

            if node.review and not (resume_past_pause and checkpoint and node_index < start_index):
                # Persist the reviewable output and a cursor *before* pausing.
                # This prevents the historical loop where resume re-ran the same
                # review node and never progressed.
                self.projects.save_stage_variants(config.project_id, Stage.T2T.value, variants)
                self.projects.save_checkpoint(
                    config.project_id,
                    "t2t_review",
                    {
                        "node_id": node.id,
                        "next_index": node_index + 1,
                        "variants": {k: v.model_dump(mode="json") for k, v in variants.items()},
                    },
                )
                self.projects.update_status(config.project_id, "paused")
                if self.vnext_store is not None:
                    from uuid import uuid4
                    from restudio.contracts.vnext import ReviewCase
                    case = ReviewCase(
                        id=f"review_{uuid4().hex[:12]}",
                        project_id=config.project_id,
                        kind="t2t_node",
                        title=f"Review T2T node: {node.id}",
                        details={"node_id": node.id, "variant_count": len(variants)},
                    )
                    self.vnext_store.put_review(case)
                await emit(ProgressEvent(
                    type=EventType.REVIEW_REQUIRED, stage=Stage.T2T, node_id=node.id,
                    message=f"Node '{node.id}' requests review ({len(variants)} variants).",
                ))
                return None
            await emit(ProgressEvent(
                type=EventType.STAGE_DONE, stage=Stage.T2T, node_id=node.id,
                message=f"Node '{node.id}' processed {len(variants)} variant(s)",
                # D7: what this node spent across all its variants (forks).
                data=({"stats": stats} if (stats := _aggregate_llm_stats(variants)) else {}),
            ))

        # If the chain ends with multiple variants and no explicit merge, keep
        # them all — T2X outputs will select by `variant`.
        self.projects.clear_checkpoint(config.project_id, "t2t_review")
        return variants

    async def _run_t2x(
        self,
        config: PipelineConfig,
        t2t_variants: dict[str, Transcript],
        emit: EmitFn,
    ) -> None:
        await emit(ProgressEvent(type=EventType.STAGE_START, stage=Stage.T2X))
        base_workdir = self.projects.workdir(config.project_id)
        outputs = config.enabled_t2x()

        async def one(out_cfg: T2XOutputConfig) -> None:
            try:
                provider = registry.get_t2x(out_cfg.provider or out_cfg.format)
                progress = _bridge(emit, Stage.T2X, out_cfg.format)

                # Select the Transcript variant this output consumes.
                variant_name = out_cfg.variant or "default"
                if variant_name not in t2t_variants:
                    # Fallback: if only one variant exists, use it regardless of name.
                    if len(t2t_variants) == 1:
                        transcript = next(iter(t2t_variants.values()))
                    else:
                        raise KeyError(
                            f"T2X output '{out_cfg.format}' wants variant '{variant_name}' "
                            f"but available variants are {sorted(t2t_variants)}"
                        )
                else:
                    transcript = t2t_variants[variant_name]

                # If the output specifies a target language or variant, expose it
                # in params so providers can prefer variant-specific text.
                params = dict(out_cfg.params)
                if out_cfg.target_lang:
                    params.setdefault("target_lang", out_cfg.target_lang)
                if out_cfg.variant:
                    params.setdefault("variant", out_cfg.variant)

                # D2: resolve a voice asset reference into provider params so
                # TTS providers use the saved voice instead of ad-hoc cloning.
                voice_id = params.get("voice_id")
                if voice_id and self.voices is not None:
                    voice = self.voices.get(voice_id)
                    if voice is not None:
                        params["_voice_ref_audio"] = voice.ref_audio_path
                        params["_voice_ref_text"] = voice.ref_text
                    else:
                        await emit(ProgressEvent(
                            type=EventType.PROGRESS, stage=Stage.T2X, node_id=out_cfg.format,
                            message=f"WARNING: voice asset '{voice_id}' not found; "
                                    "falling back to provider defaults.",
                        ))

                # Give each output its own sub-workdir so parallel siblings do not
                # stomp on each other's files (e.g. subtitles.srt).
                workdir = os.path.join(base_workdir, out_cfg.format)
                os.makedirs(workdir, exist_ok=True)

                path = await asyncio.to_thread(
                    provider.generate, transcript, config.input.path,
                    out_cfg.prompt, params, workdir, progress,
                )
                self.projects.save_artifact(config.project_id, out_cfg.format, path)
                await emit(ProgressEvent(type=EventType.OUTPUT_READY, stage=Stage.T2X,
                                         node_id=out_cfg.format, data={"artifact": path}))
            except Exception as exc:
                # One output failing must NOT abort the others (independent siblings).
                await emit(ProgressEvent(
                    type=EventType.ERROR, stage=Stage.T2X,
                    node_id=out_cfg.format, message=str(exc),
                    data={
                        "error_type": type(exc).__name__,
                        "traceback": traceback.format_exc(),
                        "provider": out_cfg.provider or out_cfg.format,
                    },
                ))

        await asyncio.gather(*(one(o) for o in outputs))  # PARALLEL fan-out
        await emit(ProgressEvent(type=EventType.STAGE_DONE, stage=Stage.T2X))

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _fork_variants(
        variants: dict[str, Transcript],
        fork_to: list[str],
        node_id: str,
    ) -> dict[str, Transcript]:
        """Replace the current variant(s) with N named copies.

        If multiple variants exist before the fork, each is replicated for every
        target name (cartesian). In practice, fork usually follows a merge or
        starts from a single default variant.
        """
        out: dict[str, Transcript] = {}
        for source_name, source_var in variants.items():
            for target_name in fork_to:
                copy = source_var.model_copy(deep=True)
                copy.meta["_variant"] = target_name
                copy.meta["_fork_from"] = source_name
                # Disambiguate key if source already had multiple variants.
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
        """Collapse named variants into a single default Transcript.

        The merged Transcript keeps the canonical `text` from the first listed
        variant and stores each variant's text under `meta["text_<variant>"]`.
        """
        missing = [v for v in merge_from if v not in variants]
        if missing:
            raise KeyError(f"Merge node '{node_id}' missing variants: {missing}")

        base = variants[merge_from[0]].model_copy(deep=True)
        base.meta.pop("_variant", None)
        base.meta["_merge_from"] = list(merge_from)

        for variant_name in merge_from:
            var = variants[variant_name]
            for base_seg, var_seg in zip(base.segments, var.segments):
                if base_seg.id != var_seg.id:
                    raise ValueError(
                        f"Merge node '{node_id}': segment ids do not align "
                        f"({base_seg.id} vs {var_seg.id})"
                    )
                base_seg.set_variant_text(variant_name, var_seg.variant_text(variant_name))

        return {"default": base}

    def _auto_resume_point(self, config: PipelineConfig) -> Stage:
        if not self.projects.has_stage(config.project_id, Stage.X2T.value):
            return Stage.X2T
        if not self.projects.has_stage(config.project_id, Stage.T2T.value):
            return Stage.T2T
        return Stage.T2X


def _aggregate_llm_stats(variants: dict[str, Transcript]) -> dict[str, int] | None:
    """D7: sum ``meta["_stats_llm"]`` across variants.

    Fork branches each ran their own LLM calls, so the node's cost is the sum
    over all of them. Returns None when no variant recorded usage (mock spine).
    """
    total: dict[str, int] = {}
    for var in variants.values():
        stats = var.meta.get("_stats_llm")
        if not isinstance(stats, dict):
            continue
        for key, value in stats.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                total[key] = total.get(key, 0) + int(value)
    return total or None


def _bridge(emit: EmitFn, stage: Stage, node_id: str | None = None):
    """Adapt a sync provider's ProgressFn(str, float) onto the async emit channel."""
    loop = asyncio.get_running_loop()

    def progress(message: str, fraction: float) -> None:
        try:
            loop.call_soon_threadsafe(
                lambda: asyncio.create_task(
                    emit(ProgressEvent(type=EventType.PROGRESS, stage=stage, node_id=node_id,
                                       message=message, fraction=fraction))
                )
            )
        except Exception:  # pragma: no cover - defensive: never kill a provider
            logger.warning("progress bridge dropped an event", exc_info=True)

    return progress
