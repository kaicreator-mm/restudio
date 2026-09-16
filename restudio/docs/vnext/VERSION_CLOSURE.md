# Restudio v0.3.0 — Version Closure Candidate

**Status:** CANDIDATE / NOT RELEASE-QUALIFIED  
**Scope:** `V0.3.0_SCOPE_FROZEN.md`  
**Standard:** `.dev-standard/VERSION`

## Implemented baseline

- v0.2.1 cleanup work is absorbed into v0.3.0; no separate v0.2.1 release is planned.
- Repository agent instructions now resolve the pinned development standard and frozen vNext product/architecture authority.
- ContentIR compatibility envelope and fixed `X2T -> T2T -> T2X` execution spine remain intact.
- Target Design labels proposal percentages as heuristic priority, requires explicit localization language, and exposes unavailable targets instead of pretending they are executable.
- `Technical Video -> Localized Technical Video` is a strong-candidate Harness with timing-aware localization, project-glossary terminology constraints, quality scoring, review-by-exception, failure/recovery guidance and two required outputs (`subtitle`, `dubbed_video`).
- Target compilation preserves the project's `glossary_id` in the compiled PipelineConfig and ProductionPlan snapshot.
- Visual Summary is explicitly blocked until Formula execution is wired; it no longer compiles to a blog/Markdown surrogate.
- ProductionPlan snapshots Harness/version, exact compiled pipeline, required outputs and acceptance criteria.
- T2X persists current-run per-output success/failure; selected stale artifact/result entries are invalidated before rerun or target reselection.
- Project and RunManager lifecycles distinguish `completed`, `partially_completed` and `failed` production outcomes; partial completion does not resurrect an older paused run.
- Recoverable T2X sibling errors do not terminate the event stream before remaining outputs and the final run state are emitted.
- Evidence acceptance uses accepted Target Spec + ProductionPlan + exact executed PipelineConfig + current output results + current on-disk artifacts + current open reviews.
- Quality-gate thresholds trigger review-by-exception and fail closed when expected scores are missing or incomplete.
- Resume past a T2T review is blocked while the checkpoint's ReviewCase remains open.
- After review resolution, resume refreshes the checkpoint from the latest editable persisted T2T stage so human corrections reach downstream outputs.
- Selecting a new Target X marks obsolete open review cases as `superseded`, preventing old production directions from blocking new Evidence.
- Pipeline contracts reject duplicate T2T node IDs and duplicate T2X output identities.
- vNext persistence exposes typed Target Spec / ProductionPlan helpers and deterministic latest-object ordering.
- Frontend distinguishes heuristic priority from confidence, exposes unresolved intent questions and blocked targets, and displays Evidence blockers.
- Version metadata is aligned to `0.3.0` for the main package and optional model runtime.

## Deterministic validation status

Authoritative deterministic validation must be attached to the **final candidate SHA**. GitHub-hosted Actions cannot currently provide that evidence because the account billing/spending precondition prevents runners from starting; affected jobs terminate with zero executed steps.

| Gate | Status | Evidence / next authority |
| --- | --- | --- |
| GitHub-hosted clean-checkout CI | BLOCKED | account billing/spending precondition; jobs do not start and execute zero steps |
| Main backend lint | NOT_RUN | run on Ubuntu Build Host against final candidate SHA |
| Main backend unit/contract | NOT_RUN | run on Ubuntu Build Host against final candidate SHA |
| Main backend compile smoke | NOT_RUN | run on Ubuntu Build Host against final candidate SHA |
| Model API lint/unit/compile | NOT_RUN | run on Ubuntu Build Host against final candidate SHA |
| Frontend typecheck/build | NOT_RUN | run Node 22 clean install/build on Ubuntu Build Host against final candidate SHA |
| Frontend lint | NOT_RUN | run on Ubuntu Build Host against final candidate SHA |
| Hygiene | NOT_RUN | repeat repository hygiene checks against final candidate SHA |

### Prior informational validation

An earlier branch tip, `b0e4697680ea4757b4013209b804511e1a7db066`, was validated on a Windows workstation with CPython 3.14 / Node 22 using the deterministic mock-spine profile:

- main backend: 212 passed, 6 skipped, 0 failed; ruff and compileall clean;
- model API: 11 passed, 0 failed; ruff and compileall clean;
- frontend: `npm ci`, TypeScript/Vite build and oxlint completed with 0 errors;
- hygiene checks passed.

This is useful regression evidence only. It is **not** authority for the current candidate because (a) Windows is not the frozen release-authority tuple and (b) additional correctness fixes were committed after that SHA.

## Release-level validation status

| Gate | Status | Reason / next authority |
| --- | --- | --- |
| Technical localization real-media Critical Journey | NOT_RUN | Ubuntu Build Host + representative technical/training video + configured model/service dependencies |
| Review-by-exception / human-correction journey | NOT_RUN | must prove unresolved review blocks resume and resolved human edits propagate into T2X outputs |
| Required-output partial-failure journey | NOT_RUN | must prove project/run partial status and Evidence rejection for failed required output |
| Hidden Validation | NOT_RUN | execute held-out normal, boundary and counterexample scenarios on final candidate SHA |
| Production packaging | NOT_RUN | qualify package only after deterministic + Critical Journey + Hidden Validation evidence |
| Release Qualification | BLOCKED | depends on all required exact-SHA gates above |

## Required Build Host evidence

The Build Host handoff must record:

1. exact candidate SHA and host/runtime profile;
2. backend/model-api/frontend deterministic command results;
3. a real Technical Video -> Localized Technical Video Critical Journey using an attached project glossary and explicit target language;
4. quality exception -> human edit -> resolve -> resume -> subtitle + dubbed-video output evidence;
5. partial required-output failure and stale-artifact counterexample evidence;
6. Hidden Validation summary covering normal, boundary and counterexample cases;
7. packaging/install/launch smoke result.

If any implementation defect is found, apply the smallest necessary fix to the v0.3.0 branch, freeze the new candidate SHA, and rerun the affected authority gates. Do not lower acceptance criteria to make the candidate pass.

## Closure rule

A deterministic exact-SHA PASS establishes a mergeable **v0.3.0 development baseline**. A qualified v0.3.0 release additionally requires the real-media Critical Journey, Hidden Validation and packaging gates to PASS on the frozen candidate identity. Until then the PR must remain a candidate and must not be described as release-qualified.
