# Restudio Project Overrides

## Project Identity

- Repository: `kaicreator-mm/restudio`
- Product / Service: Restudio
- Standard revision: read `.dev-standard/VERSION`

## Structure Profile

- Repository profile: monorepo-like product repository
- Main modules:
  - `restudio/` — product API, domain/compiler/runtime, local persistence and React frontend
  - `restudio-model-api/` — optional local GPU/model runtime
  - `restudio/docs/vnext/` — frozen vNext product/architecture evidence and version evidence
- Intentional deviation: the web frontend remains nested under `restudio/frontend/` for the current baseline rather than a repo-root `apps/` layout. Do not restructure solely for aesthetics during v0.3.0.

## Validation Execution Profile

- Linux validation: GitHub-hosted clean checkout for deterministic checks; Ubuntu Build Host required for real media/model Critical Journey and Hidden Validation.
- Windows validation: NOT_RUN — not a v0.3.0 release-authority tuple unless a frozen packaging requirement adds it.
- macOS validation: NOT_APPLICABLE — no current frozen macOS release target.
- Real GPU/media validation: Ubuntu Build Host with representative source media and configured model/professional-service dependencies.

## CI Profile

- CI profile: minimal
- CI intent: independent clean-checkout lint/unit/build smoke only. Do not move expensive real-model media E2E, Critical Journey, Hidden Validation or release packaging into GitHub Actions by default.
- Exact-SHA fallback/review policy: if CI is unavailable, run the same deterministic checks on the Ubuntu Build Host against the exact candidate SHA and attach results to the engineering handoff/PR.

## Required Commands

### Main backend

- Bootstrap: `cd restudio && python -m pip install -e '.[dev]'`
- Lint: `cd restudio && ruff check src tests`
- Unit/contract: `cd restudio && python -m pytest -q`
- Syntax/import smoke: `cd restudio && python -m compileall -q src tests`

### Model API

- Bootstrap: `cd restudio-model-api && python -m pip install -e . pytest pytest-asyncio ruff`
- Lint: `cd restudio-model-api && ruff check src tests`
- Unit/contract: `cd restudio-model-api && python -m pytest -q`
- Syntax/import smoke: `cd restudio-model-api && python -m compileall -q src tests`

### Frontend

- Bootstrap: `cd restudio/frontend && npm ci`
- Typecheck/build: `cd restudio/frontend && npm run build`
- Lint: `cd restudio/frontend && npm run lint`

### Release-level validation

- Critical Journey: NOT_RUN — execute on the Ubuntu Build Host with real representative media/model/service dependencies for the frozen v0.3.0 journey.
- Hidden Validation: NOT_RUN — execute from a candidate-frozen exact SHA on the Ubuntu Build Host; keep hidden inputs outside repository-visible test fixtures.
- Production package: NOT_RUN — packaging is not claimed complete by code/unit CI alone.

## Runtime / Platform Requirements

- Main backend: Python 3.11+; release clean-check uses Python 3.12 unless later frozen otherwise.
- Frontend: Node 22 clean-build profile.
- Storage: local-first project files + SQLite metadata; no queue is required for v0.3.0.
- Heavy media/model dependencies remain optional and lazily loaded.

## Project-specific Hard Boundaries

- Product authority is `restudio/docs/vnext/PRD_vNext_FROZEN.md`; legacy `restudio/docs/PRD.md` is historical implementation context and must not override vNext semantics.
- Architecture authority is the frozen product principles plus `restudio/docs/vnext/L2_ARCHITECTURE_EVIDENCE.md` and version-specific frozen scope.
- The top-level execution topology remains `X2T -> T2T -> T2X`; do not introduce a general DAG/node-graph product.
- `PipelineConfig` is a compiled/advanced execution contract, not the primary product model.
- Restudio owns Content IR, Target Design, Transformation Harness, production/review/evidence semantics and professional-service orchestration decisions.
- Do not duplicate Cairn, dx-service, YISHU, Audio Platform or Formula domain ownership inside Restudio.
- Keep the zero-heavy-dependency mock spine green and keep heavy imports lazy.
- Evidence acceptance must be based on current-run required outputs/reviews/artifacts, never merely on a runtime `DONE/completed` flag.

## Required Release Gates

- Frozen v0.3.0 scope/architecture preserved — authority: Frozen PRD + L2 + version scope.
- Main backend lint/unit/contract PASS on exact candidate SHA — authority: project override.
- Model API deterministic lint/unit PASS on exact candidate SHA — authority: project override.
- Frontend typecheck/build/lint PASS on exact candidate SHA — authority: project override.
- Technical Video -> Localized Technical Video Critical Journey PASS with real representative media/services — authority: v0.3.0 scope.
- Evidence-first completion/partial-failure scenarios PASS — authority: Frozen PRD + v0.3.0 scope.
- Hidden Validation PASS on candidate-frozen SHA — authority: development standard release qualification.

## Ownership / Sensitive Areas

- `restudio/src/restudio/contracts/`, `vnext/`, `pipeline/` and frozen vNext docs are architecture-sensitive; changes must preserve the product/architecture locks above.
- Professional-service adapters must not leak external service schemas into Restudio-owned Content IR/contracts.
