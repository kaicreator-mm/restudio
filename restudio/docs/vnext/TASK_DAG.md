# Restudio v0.2.0 Task DAG

Status: implemented baseline.

```text
P0 Closure
 ├─ review checkpoint/resume
 ├─ safe path-derived IDs
 ├─ secret/package hygiene
 └─ Model API auth boundary
      ↓
P1 Contracts / Content IR
      ↓
P2 Transformation Harness compiler
      ↓
P3 Collaborative Target Design
      ↓
P4 Professional service ports / anti-corruption adapters
      ↓
P5 Hybrid UI (Production default, Pipeline Advanced)
      ↓
P6 Review → Rule → Production Memory / Evidence
      ↓
P7 Critical validation + CI / release qualification
```

## Acceptance gates

- Preserve the fixed `X2T → T2T → T2X` execution topology.
- Legacy tests stay green.
- ContentIR ↔ Transcript round-trip is lossless for v1 fields.
- Target Design does not infer critical target language from nationality/audience alone.
- Harness compiles deterministically to PipelineConfig.
- Reviewed T2T output is persisted before pause and resume starts after the reviewed node.
- Path traversal IDs are rejected.
- Model API capability endpoints share the same authentication boundary when a key is configured.
- CI verifies Python, model API, frontend build/lint and repository hygiene.
