# Restudio v0.3.0 — Local Agent Completion Handoff

This document is the executable handoff for finishing v0.3.0 on the Ubuntu Build Host.

## Authority and scope

Read in this order before changing code:

1. `.dev-standard/VERSION`
2. `.dev-standard/PROJECT_OVERRIDES.md`
3. `AGENTS.md`
4. `restudio/docs/vnext/PRD_vNext_FROZEN.md`
5. `restudio/docs/vnext/L2_ARCHITECTURE_EVIDENCE.md`
6. `restudio/docs/vnext/V0.3.0_SCOPE_FROZEN.md`
7. `restudio/docs/vnext/VERSION_CLOSURE.md`
8. GitHub Issue #2

v0.2.1 is absorbed into v0.3.0. Do not create a separate v0.2.1 release.

Do not expand the frozen scope. The goal is to qualify the existing Strong Transformation Core candidate, fix only defects exposed by validation, and close the version.

## Starting state

- Repository: `kaicreator-mm/restudio`
- Branch: `feat/v0.3.0-strong-transformation-core`
- PR: #1 `feat: v0.3.0 strong transformation core`
- Build Host handoff: Issue #2
- GitHub-hosted Actions are currently BLOCKED before runner execution by the account billing/spending precondition. Do not wait for Actions and do not treat their zero-step failures as code failures.
- An earlier Windows validation passed on `b0e4697680ea4757b4013209b804511e1a7db066`, but that SHA predates later correctness fixes and is informational only.

Always begin by fetching the branch and recording the exact current HEAD. That HEAD, not any SHA copied from an older comment, is the candidate to validate.

## Completion policy

You are responsible for completing the version, not merely reporting test output.

If a deterministic, Critical Journey, Hidden Validation, packaging, install, or launch check finds an implementation defect:

1. diagnose the root cause;
2. make the smallest necessary fix on `feat/v0.3.0-strong-transformation-core`;
3. add or strengthen a regression test when practical;
4. commit and push the fix;
5. record the new exact candidate SHA;
6. rerun every affected gate, plus any dependent gate whose evidence is invalidated by the change.

Do not weaken acceptance criteria, remove tests, convert failures to skips without a real environment justification, or mark a gate PASS without execution evidence.

## Phase A — clean exact-SHA deterministic validation

Use a clean checkout/worktree of the current branch HEAD on Ubuntu. Record OS, CPU/GPU, Python, Node/npm and relevant model/runtime versions.

### Main backend

```bash
cd restudio
python -m pip install -e '.[dev]'
ruff check src tests
python -m compileall -q src tests
python -m pytest -q
```

Expected semantic coverage includes the v0.3.0 tests for Evidence, partial completion, stale artifacts, review lifecycle, glossary continuity and stream behavior.

### Model API

```bash
cd ../restudio-model-api
python -m pip install -e . pytest pytest-asyncio ruff
ruff check src tests
python -m compileall -q src tests
python -m pytest -q
```

### Frontend

Use Node 22 and a clean dependency install:

```bash
cd ../restudio/frontend
npm ci
npm run build
npm run lint
```

### Hygiene

Verify no committed/runtime leakage such as `.env`, root/project `node_modules`, `*.db`, `*.sqlite*`, private keys, credentials or token-like secrets. Use `.github/workflows/ci.yml` hygiene logic as a reference even though hosted Actions are blocked.

## Phase B — real Technical Video Critical Journey

Use a representative real technical/training **video**. This must not be a mock-only run.

1. Create/configure a Restudio project with the real video.
2. Attach a project glossary containing representative technical terminology.
3. Start Target Design.
4. Explicitly confirm the target language. Prefer `my-MM` when the available TTS/model stack supports it; otherwise record the tested language and why.
5. Select `Technical Video -> Localized Technical Video`.
6. Confirm the generated ProductionPlan and PipelineConfig preserve the project's `glossary_id`.
7. Execute source understanding and technical localization.
8. Exercise the quality judge and Review-by-Exception path; at least one scenario must create a review exception.
9. Prove `resume_past_pause=true` is rejected while the matching ReviewCase is OPEN.
10. Edit at least one reviewed T2T segment through the persisted review/edit surface.
11. Resolve the ReviewCase and resume.
12. Prove the human-edited T2T content, not the pre-review checkpoint snapshot, reaches T2X.
13. Produce both required outputs: `subtitle` and `dubbed_video`.
14. Fetch the Evidence package.
15. Evidence may be accepted only if the accepted Target Spec, ProductionPlan, exact executed PipelineConfig, required current-run output results, real current artifact files and review state all agree.

Record artifact paths/identities and the Evidence check summary.

## Phase C — required counterexamples and boundaries

All cases below are release gates, not optional exploratory tests.

### Required-output partial failure

Force one required T2X output to fail while its sibling succeeds.

Expected:

- project status = `partially_completed`;
- RunManager status = `partially_completed`;
- recoverable sibling error does not terminate the stream early;
- final run event still arrives;
- Evidence rejects acceptance because a required output failed.

### Stale artifact protection

1. Produce a successful output.
2. Rerun that output with a forced failure.
3. Prove the old artifact/result cannot satisfy current Evidence.

### Quality fail-closed

Force a missing or incomplete quality-judge score.

Expected: Review is required; the run must not silently pass the quality gate.

### Review bypass protection

Attempt to resume past the current review checkpoint while its ReviewCase is still OPEN.

Expected: resume rejected.

### Human correction persistence

After resolving review, confirm resume uses the latest persisted editable T2T stage, not the stale checkpoint transcript snapshot.

### Target reselection

Select a new Target X after an earlier direction has an OPEN review.

Expected:

- prior output acceptance is invalidated;
- obsolete OPEN reviews become `superseded`;
- old review cases do not block new Target Evidence.

### Glossary continuity

Attach a project glossary before Target selection, compile the Harness, and prove `glossary_id` remains in the exact ProductionPlan/PipelineConfig used for execution and terms are available to compatible T2T providers.

### Advanced Pipeline drift

Change the executable PipelineConfig away from the compiled ProductionPlan snapshot and execute it.

Expected: Evidence rejects with `pipeline_matches_production_plan = false`.

### Unsupported source

Audio-only input must not compile the current `localized_video` Harness because the current dubbed-video renderer requires video input.

### Blocked target

`Visual Summary` must remain non-executable until Formula visual-production execution is actually wired. Do not substitute Markdown/blog output and call it a visual artifact.

## Phase D — Hidden Validation

Use held-out inputs outside repository-visible fixtures. Cover normal, boundary and counterexample cases, including at least:

- model/part identifiers;
- measurements and numbers;
- safety warnings;
- procedural order;
- terminology consistency;
- timing-constrained localization;
- long/difficult segments;
- malformed or partial quality-judge output;
- required T2X sibling failure and recovery;
- stale artifact/result protection;
- review correction persistence/resume behavior;
- target reselection and review supersession;
- Evidence rejection on plan/pipeline drift.

Do not commit hidden inputs. Commit only safe summaries or evidence references needed for closure.

## Phase E — packaging / install / launch

Use the repository's actual packaging/deployment path. If the current repository lacks a complete documented packaging path, determine the minimum intended v0.3.0 distributable from existing project structure and document the command/artifact used rather than inventing a new product architecture.

Required smoke:

1. build/package the candidate;
2. install/start it in a clean enough environment;
3. verify `/health` reports Restudio v0.3.0;
4. perform a minimal project/API/UI startup smoke;
5. record package identity/checksum when applicable.

If packaging is genuinely impossible because an external platform dependency is absent, create a precise GitHub Issue with reproduction, missing prerequisite and impact. Do not claim Release Qualification PASS.

## Phase F — close the version

Only after all required deterministic, real-media Critical Journey, counterexample, Hidden Validation and packaging gates PASS on the final exact candidate SHA:

1. update `restudio/docs/vnext/VERSION_CLOSURE.md` with actual counts, host/runtime tuple, final SHA, Critical Journey evidence, Hidden Validation summary and package identity;
2. post the same concise evidence summary to PR #1 and Issue #2;
3. ensure PR #1 still contains only v0.3.0 frozen-scope changes and is mergeable;
4. merge PR #1 into `main` using the repository's normal merge policy;
5. verify `main` contains the validated candidate content;
6. create/finalize the v0.3.0 tag/baseline if the repository's pinned development standard requires it and permissions/tools allow it;
7. close Issue #2 as completed.

If any required release gate remains BLOCKED, do **not** merge/tag as release-qualified. Leave PR #1 open, update Closure with the exact blocker, and create or update the narrow issue needed for the missing environment/action.

## Final report format

Return a concise structured report containing:

- final candidate SHA;
- commits/fixes made by the local agent;
- backend test/lint/compile results;
- model-api test/lint/compile results;
- frontend build/lint results;
- hygiene result;
- real-media Critical Journey result;
- required counterexample results;
- Hidden Validation result;
- packaging/install/launch result;
- final Evidence acceptance summary;
- PR #1 merge status;
- Issue #2 status;
- v0.3.0 tag/baseline status;
- any remaining blocker, with GitHub Issue number if one exists.

The task is finished only when the version is either (a) fully qualified and closed, or (b) blocked solely by a clearly documented external/environment prerequisite that cannot be completed on the Build Host.