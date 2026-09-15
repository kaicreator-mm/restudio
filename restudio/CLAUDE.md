# CLAUDE.md — read me first

You are developing **restudio**: a local-first, deeply-controllable workstation that
turns one long video into many languages and many formats. This file is your
contract. The architecture and the design *locks* below were decided deliberately —
**do not re-litigate or "improve" them without explicit instruction.**

## What this is (and is NOT)

- **IS**: a *local-first* tool that takes a long video → produces a **dubbed video +
  bilingual subtitles + a publishable blog/show-notes**, while a **glossary** is fed
  and auto-applied so quality stays consistent. Built on a fixed pipeline.
- **IS NOT**: "another video translator." Translation is the hook; the product is the
  surrounding system (quality control, asset accumulation, multi-format re-generation).
- Target user: **long-form knowledge/education** creators (YouTube deep-dives, courses,
  programming tutorials). Not short-form one-click dubbing.

## The architecture: X2T → T2T → T2X (fixed, serial, config-driven)

```
X2T (media→text)        T2T (text→text)          T2X (text→media)
multimodal convergence  serial node chain        parallel fan-out
many sources → 1 text   clean→glossary→translate one data hub → N outputs
```

### DESIGN LOCKS — treat as invariants

1. **The inter-stage contract is TEXT with structured metadata.** A `Transcript` of
   `Segment`s flows between stages. `Segment.text` is mandatory; `start_ms/end_ms/speaker_id`
   are **optional** and exist **only for time-based sources (video/audio)**. `Segment.meta`
   and `Transcript.meta` may carry structured metadata, including execution semantics
   (`_variant`, `_fork_from`, `_merge_from`) and per-variant text (`text_<variant>`).
   Never assume timing exists. Text/image (OCR) sources have none. (`contracts/segment.py`)
2. **Three fixed stages, serial. No DAG, no node-graph editor.** "Building the
   pipeline" means *don't weld the three stages into one function* — each stage's
   output is persisted so we can resume, re-run one stage, and pause for review. It
   does **not** mean building a general workflow engine.
3. **Change config, NOT topology.** Users pick, per node: implementation (provider),
   params, and prompt. They **cannot** add/remove/rewire stages. This rule applies to
   **all three stages equally**.
4. **Config follows implementation, not stage.** Each node has a free-form `params`
   dict whose meaningful keys are *declared by the selected provider* via
   `param_schema()` (`interfaces/_common.py::ParamSpec`). Whether a node has a
   meaningful **prompt** depends on whether its provider is an **LLM-class**
   implementation — **not** on which stage it's in. (An X2T slot holding a multimodal
   LLM *does* take a prompt; see `providers/x2t/multimodal_llm.py`.)
5. **Stage shapes differ — do NOT force symmetry.**
   - X2T = **single** config object (many-in → one text)
   - T2T = **ordered list** of nodes (serial chain; order = execution order). Nodes
     may declare `fork_to`/`merge_from` to create/collapse named `Transcript` variants
     within the stage. Variants run in parallel.
   - T2X = **list** of outputs (parallel fan-out; independent siblings, one failing
     must not abort the others)
6. **Glossary is QUALITY infrastructure, not a nice-to-have.** It has active
   management (pre-seed/view/edit) AND passive accumulation (proofreading writeback),
   and is injected into the translate node's prompt to enforce consistency.
7. **The moat is workflow dependency, not data hostage.** Glossary/voice/memory get
   *applied automatically* every run. Keep export controlled (V1+); do not turn the
   glossary into a one-click portable CSV.

## The spine runs on MOCKS — keep it green

The pipeline runs end-to-end with **zero heavy deps** via the `mock` providers
(`providers/*/mock.py`). This is how `pytest` and quick smoke runs work. **Never
delete or break the mock providers**, and never make the spine import a heavy model
at module load. Heavy deps (faster-whisper, demucs, pyannote, rubberband, TTS) are
**optional extras** — import them *lazily inside* the provider method, and raise a
friendly error if missing.

When implementing a real provider, **use the matching `mock.py` as the shape
reference** and keep `tests/` passing.

## Where things go

```
src/restudio/
  contracts/      Pydantic data contracts — the locked shapes (segment, pipeline)
  interfaces/     Protocols: X2TProvider / T2TProvider / T2XProvider + ParamSpec
  providers/      Concrete implementations, one folder per stage. registry.py = simple
                  explicit lookup (NOT a plugin system — adding a provider is one line)
  pipeline/       orchestrator.py (the spine) + events.py (progress events)
  media/          ffmpeg_ops (functional) + separation/vad/timing (stubs w/ specs)
  glossary/       store.py — quality infrastructure
  projects/       db.py (sqlite schema) + store.py (resume/rerun persistence)
  api/            REST routes (projects, glossary) ; main.py has the WS runner
tests/            spine end-to-end on mocks — keep green
docs/             ARCHITECTURE.md (deep), PRD.md (full requirements)
TASKS.md          ordered backlog — work in this order
```

## Conventions

- Python 3.11+, `from __future__ import annotations`, modern typing (`X | None`,
  `list[...]`). Pydantic v2.
- Providers are **sync** (model code is sync); the orchestrator runs them off the
  event loop via `asyncio.to_thread`. Don't make providers async.
- Progress: providers call `on_progress(message, fraction)`. The orchestrator bridges
  it to the async event channel.
- Timestamps are **absolute ms ints** and are the canonical clock — align using
  absolute values, never relative accumulation (avoids long-video drift).
- Keep new modules small and single-purpose. Match existing file style.

## How to run / verify

```bash
pip install -e ".[dev]"      # light spine + test tooling
pytest                       # full pipeline on mocks must pass
uvicorn restudio.main:app --reload   # then GET /health, /api/providers
```

## What NOT to do (these have bitten this project's design before)

- ❌ Do not build a node-graph / free-wiring editor (ComfyUI/Dify style). Fixed 3
  stages. UI is a 3-stage accordion of configs.
- ❌ Do not add a dynamic plugin/registry framework. The dict in `registry.py` is the
  intended mechanism for MVP.
- ❌ Do not assume `Segment` has timestamps. Check `has_timing` / `Transcript.is_timed`.
- ❌ Do not add features "because ffmpeg makes it easy." Selection criterion is "does
  the closed loop need it," not "is it simple." (Freeze-frame retiming, transitions,
  color, watermarks, PiP → V1+.)
- ❌ Do not gate the glossary behind a paywall or treat it as optional polish — it's a
  quality dependency in MVP.
- ❌ Do not introduce gRPC, Docker-on-desktop, or a remote compute node. MVP is a
  local single-process app; progress streams over WebSocket. (Those are V1/V2.)
- ❌ Do not break the `mock` providers or make the spine import heavy models eagerly.

## When unsure

Prefer the smallest change that keeps the spine green and honors the locks. If a
request seems to conflict with a lock, surface the conflict rather than silently
working around it. Deeper rationale lives in `docs/ARCHITECTURE.md`; the full,
itemized requirements (F1–F10, non-goals, roadmap) live in `docs/PRD.md`; the ordered
work plan is in `TASKS.md`.

## Documentation Maintenance

代码修改后，必须同步更新对应文档。文档位置：`docs/`。

| 修改内容 | 更新文档 |
|----------|----------|
| contracts/ 模块 | `docs/modules/contracts.md` |
| interfaces/ 模块 | `docs/modules/interfaces.md` |
| pipeline/ 模块 | `docs/modules/pipeline.md` |
| providers/ 模块 | `docs/modules/providers.md` |
| glossary/ 模块 | `docs/modules/glossary.md` |
| projects/ 模块 | `docs/modules/projects.md` |
| api/ 模块 | `docs/modules/api.md` |
| 通用开发指南 | `docs/key-points.md` |

**检查清单**：修改代码 → 检查并更新对应模块文档 → 更新 `docs/index.md` 模块索引（必要时）
