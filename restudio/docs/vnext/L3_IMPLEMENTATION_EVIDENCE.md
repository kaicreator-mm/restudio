# Restudio v0.2.0 — L3 Implementation Evidence

The implementation follows the L2 rule: add product/domain structure above the existing execution spine rather than replacing it.

## Reference patterns used

1. **Compiler IR pattern** — Source reader → canonical IR → transforms → writer; applied as ContentIR compatibility envelope over Transcript.
2. **Schema-driven target state** — human intent and Target-X Specification are structured contracts; chat produces structured state rather than becoming the state store.
3. **Template/compiler pattern** — Transformation Harness is declarative and compiles to the existing PipelineConfig; it cannot introduce arbitrary topology.
4. **Anti-corruption boundary** — Restudio owns Knowledge/Reasoning/Translation/Audio/Visual ports; HTTP adapters translate external service DTOs/errors.
5. **Durable HITL checkpoint** — reviewed T2T variants and a next-node cursor are persisted before emitting REVIEW_REQUIRED.
6. **Evidence-first completion** — EvidencePackage recomputes acceptance from current project, review and artifact state.

## Task-level test priority

Tests → contracts/interfaces → core implementation → failure handling → UI/examples.

The included `tests/test_vnext.py`, legacy orchestrator/API suites, model-api auth test and GitHub Actions are the executable reference pack for this baseline.
