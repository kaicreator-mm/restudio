# Restudio v0.3.0 — Version Closure Candidate

**Status:** CANDIDATE / NOT RELEASE-QUALIFIED  
**Scope:** `V0.3.0_SCOPE_FROZEN.md`  
**Standard:** `.dev-standard/VERSION`

## Implemented baseline

- v0.2.1 cleanup work is absorbed into v0.3.0; no separate v0.2.1 release is planned.
- Repository agent instructions now resolve the pinned development standard and frozen vNext product/architecture authority.
- ContentIR compatibility envelope and fixed `X2T -> T2T -> T2X` execution spine remain intact.
- Target Design now labels proposal percentages as heuristic priority, requires explicit localization language, and exposes unavailable targets instead of pretending they are executable.
- `Technical Video -> Localized Technical Video` is promoted to a strong-candidate Harness with timing-aware localization, terminology constraints, quality scoring, review-by-exception, failure/recovery guidance and two required outputs (`subtitle`, `dubbed_video`).
- Visual Summary is explicitly blocked until Formula execution is wired; it no longer compiles to a blog/Markdown surrogate.
- ProductionPlan snapshots Harness/version, required outputs and acceptance criteria.
- T2X persists current-run per-output success/failure; selected stale artifact/result entries are invalidated before rerun.
- Runtime distinguishes `completed`, `partially_completed` and `failed` T2X outcomes.
- Evidence acceptance uses accepted Target Spec + ProductionPlan + current output results + current artifacts + open reviews rather than `completed` plus “any artifact”.
- Quality-gate thresholds can trigger review-by-exception and fail closed when expected scores are absent.
- Pipeline contracts reject duplicate T2T node IDs and duplicate T2X output identities.
- vNext persistence now exposes typed Target Spec / ProductionPlan helpers.
- Frontend explicitly distinguishes heuristic priority from confidence, exposes unresolved intent questions and blocked targets, and displays Evidence blockers.
- Version metadata is aligned to `0.3.0` for the main package and optional model runtime.

## Deterministic validation status

These statuses must be updated only from exact-SHA execution evidence:

| Gate | Status | Evidence |
| --- | --- | --- |
| Main backend lint | NOT_RUN | pending clean-checkout validation |
| Main backend unit/contract | NOT_RUN | pending clean-checkout validation |
| Main backend compile smoke | NOT_RUN | pending clean-checkout validation |
| Model API lint/unit | NOT_RUN | pending clean-checkout validation |
| Frontend typecheck/build | NOT_RUN | pending clean-checkout validation |
| Frontend lint | NOT_RUN | pending clean-checkout validation |

## Release-level validation status

| Gate | Status | Reason |
| --- | --- | --- |
| Technical localization real-media Critical Journey | NOT_RUN | requires Ubuntu Build Host + representative media/model/service configuration |
| Hidden Validation | NOT_RUN | run only after candidate SHA is frozen |
| Production packaging | NOT_RUN | no package qualification claim before release-level gates |
| Release Qualification | BLOCKED | depends on Critical Journey + Hidden Validation + required exact-SHA evidence |

## Closure rule

A green deterministic PR/CI establishes a mergeable **v0.3.0 development baseline**. It does not by itself change the release-level rows above to PASS and must not be described as a qualified release.
