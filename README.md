# Restudio v0.3.0

Restudio is an **AI-native workstation for reproducing existing valuable content into higher-value downstream content**.

v0.3.0 absorbs the planned v0.2.1 baseline cleanup and focuses on a **Strong Transformation Core** rather than expanding the number of weak targets.

```text
Existing Valuable X
  -> Source Understanding / Content IR
  -> Human Intent + Collaborative Target Design
  -> Target X Specification
  -> Transformation Harness
  -> compiled PipelineConfig
  -> X2T -> T2T -> T2X
  -> Review / Validation / Evidence
  -> High-quality Target X
```

## v0.3.0 focus

The first strong-candidate journey is:

```text
Technical / training video
  -> explicit target-language confirmation
  -> terminology- and timing-aware localization
  -> quality scoring
  -> review by exception
  -> subtitle + dubbed video
  -> acceptance from current-run Evidence
```

Important correctness changes:

- runtime `completed` is no longer equivalent to product acceptance;
- T2X records every current output as succeeded/failed;
- reruns invalidate stale artifact/result entries for outputs being regenerated;
- Evidence checks the accepted Target Spec, compiled ProductionPlan, required outputs, current artifacts and unresolved reviews;
- partial sibling success cannot hide a failed required output;
- Visual Summary is explicitly unavailable until Formula execution is wired instead of producing Markdown as a fake visual artifact.

## Repository

- `restudio/` — Python/FastAPI product backend, Content IR, Target Design, Harness compiler, fixed three-stage runtime, Evidence and React/TypeScript frontend.
- `restudio-model-api/` — optional local GPU/model compatibility/fallback runtime.
- `.dev-standard/` — immutable engineering-standard pin and project-specific validation/release rules.
- `restudio/docs/vnext/PRD_vNext_FROZEN.md` — frozen product authority.
- `restudio/docs/vnext/L2_ARCHITECTURE_EVIDENCE.md` — architecture evidence/decision.
- `restudio/docs/vnext/V0.3.0_SCOPE_FROZEN.md` — frozen v0.3.0 version scope and acceptance gates.

## Architectural locks

- Existing-X first; Restudio is not a blank-canvas generic agent.
- `X2T -> T2T -> T2X` remains fixed; no generic DAG editor.
- Product state is structured; chat is not the database.
- Transformation Harnesses compile into `PipelineConfig`; provider configuration is implementation detail.
- Professional-service schemas do not leak into Restudio-owned Content IR.
- Evidence, not a process `DONE` event, decides accepted completion.

## Deterministic verification

```bash
cd restudio
python -m pip install -e '.[dev]'
ruff check src tests
python -m compileall -q src tests
python -m pytest -q

cd ../restudio-model-api
python -m pip install -e . pytest pytest-asyncio ruff
ruff check src tests
python -m compileall -q src tests
python -m pytest -q

cd ../restudio/frontend
npm ci
npm run build
npm run lint
```

These deterministic checks are not substitutes for the real-media Critical Journey or Hidden Validation required for release qualification. See `.dev-standard/PROJECT_OVERRIDES.md` and `restudio/docs/vnext/VERSION_CLOSURE.md`.
