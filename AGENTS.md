# AGENTS.md

Restudio follows the immutable `kaicreator-mm/ai-development-standard` revision recorded in `.dev-standard/VERSION`.

## Read order

1. Read `.dev-standard/VERSION`.
2. Read `.dev-standard/PROJECT_OVERRIDES.md`.
3. Resolve and read the pinned standard revision's `AGENTS.md` and concern-specific standards.
4. Read `restudio/docs/vnext/PRD_vNext_FROZEN.md` for current product authority.
5. Read `restudio/docs/vnext/L2_ARCHITECTURE_EVIDENCE.md` plus the current version scope/closure evidence for architecture/version work.

## Current product/architecture locks

- Restudio is an AI-native workstation for transforming existing valuable content into higher-value downstream content; it is not only a video translator.
- Existing X first; human intent and structured Target X Specification precede production.
- Transformation Harnesses encode professional practice and compile downward into the fixed `X2T -> T2T -> T2X` execution spine.
- The three top-level stages stay fixed. Do not introduce a generic DAG/node-graph product.
- `PipelineConfig` is a low-level compiled/Advanced execution contract, not the primary product model.
- Content IR and product state are Restudio-owned; chat is not the system of record.
- Professional services retain their boundaries: Cairn (knowledge), dx-service (reasoning), YISHU (translation/localization), Audio Platform (audio production), Formula (visual production).
- Review is increasingly exception-driven; Evidence decides product acceptance. Runtime `DONE/completed` alone is never acceptance proof.
- Keep mock providers and the zero-heavy-dependency spine green; heavy model dependencies must remain optional/lazy.

## Source-of-truth note

`restudio/docs/PRD.md`, `restudio/docs/ARCHITECTURE.md` and older video-localization instructions are legacy implementation/history documents. They may explain existing code, but they do **not** override the frozen vNext PRD, L2 decisions, version scope, project overrides, or pinned engineering standard.

## Change discipline

- Preserve frozen product/architecture semantics; do not lower gates to make tests green.
- Keep changes small enough to review and attach truthful exact-SHA validation evidence.
- Do not claim Critical Journey, Hidden Validation, packaging, or release qualification unless they were actually executed on the required environment/profile.
