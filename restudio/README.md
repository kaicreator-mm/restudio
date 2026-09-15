# Restudio v0.2.0

Restudio is an **AI-native workstation for reproducing existing valuable content into higher-value downstream content**.

> “我已经有一份有价值的内容。我知道它还能发挥更多价值，但不一定完全知道应该把它做成什么、怎样做，以及怎样保证质量。帮我和 AI 一起确定最合适的下游产物，并专业地把它们生产出来。”

The vNext product model is:

```text
Existing Valuable X
  → Understand X / Human Intent
  → Collaborative Target Design
  → Target X Specification
  → Transformation Harness
  → X2T → T2T → T2X
  → Review / Validation / Evidence
  → High-quality Target X
```

## Repository

- `restudio/` — main API, fixed three-stage compiler, Content IR compatibility layer, Target Design, Harness compiler, Review/Rule/Memory/Evidence and React UI.
- `restudio-model-api/` — optional local GPU/model service wrappers.
- `restudio/docs/vnext/PRD_vNext_FROZEN.md` — frozen product baseline.
- `restudio/docs/vnext/L2_ARCHITECTURE_EVIDENCE.md` — L2 architecture evidence.

## Key architectural locks

- Existing-X first. Restudio is not a blank-canvas generic agent.
- `X2T → T2T → T2X` remains fixed; no generic DAG editor.
- Product state is structured; chat is not the database.
- Transformation Harness compiles downward into the existing `PipelineConfig` execution core.
- Professional services use Restudio-owned ports/adapters rather than leaking external schemas into Content IR.
- UI direction is Chat + context-aware dynamic forms + mature professional interaction patterns; the old Pipeline UI remains Advanced mode.

## Verify

```bash
cd restudio
pip install -e '.[dev]'
pytest -q

cd ../restudio-model-api
pip install -e . pytest pytest-asyncio
pytest -q

cd ../restudio/frontend
npm ci
npm run build
npm run lint
```

GitHub Actions runs the same clean-room gates.
