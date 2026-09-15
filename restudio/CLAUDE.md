# CLAUDE.md

This file is a local execution pointer, not a separate product contract.

Before modifying Restudio:

1. Read repository-root `AGENTS.md`.
2. Read `.dev-standard/VERSION` and `.dev-standard/PROJECT_OVERRIDES.md`.
3. Resolve the exact pinned `ai-development-standard` revision.
4. Read `docs/vnext/PRD_vNext_FROZEN.md`.
5. Read `docs/vnext/L2_ARCHITECTURE_EVIDENCE.md` and the current version scope/closure evidence.

## Non-negotiable current architecture

```text
Existing Valuable X
  -> Source Understanding / Content IR
  -> Human Intent + Collaborative Target Design
  -> Target X Specification
  -> Transformation Harness
  -> compiled PipelineConfig
  -> X2T -> T2T -> T2X
  -> Review / Validation / Evidence
```

- Keep the top-level `X2T -> T2T -> T2X` topology fixed; no general DAG/node-graph editor.
- Treat `PipelineConfig` and providers as execution implementation, not the product model.
- Keep structured product state durable; chat is not the database.
- Preserve professional-service boundaries and Restudio-owned anti-corruption adapters.
- Do not represent an unimplemented professional output with a lower-fidelity fake output. Mark the target/harness blocked instead.
- Current-run output results and required-output Evidence determine acceptance; stale artifacts or a runtime `completed` flag must never create false acceptance.
- Keep mock-based deterministic tests green and heavy dependencies lazy/optional.

## Legacy documentation

`docs/PRD.md` and `docs/ARCHITECTURE.md` describe the historical video-localization baseline and existing execution implementation. Use them when maintaining legacy code, but they cannot override vNext product/architecture authority.

## Validation truthfulness

Use commands and gates from `.dev-standard/PROJECT_OVERRIDES.md`. Never report Critical Journey, Hidden Validation, packaging or release qualification as PASS unless the required exact-SHA environment actually executed them.
