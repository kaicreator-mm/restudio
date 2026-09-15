from __future__ import annotations

import json
from pathlib import Path

from restudio.contracts.vnext import (
    EvidencePackage,
    ProductionPlan,
    ReviewCase,
    TargetXSpecification,
)

_TERMINAL_EXECUTION_STATUSES = {"completed", "partially_completed"}


def _artifact_is_present(info: dict | None) -> bool:
    if not isinstance(info, dict):
        return False
    path = info.get("path")
    return isinstance(path, str) and bool(path) and Path(path).is_file()


def _pipeline_matches_plan(project: dict, plan: ProductionPlan | None) -> bool:
    if plan is None:
        return False
    raw = project.get("config")
    if raw is None:
        return False
    try:
        current = json.loads(raw) if isinstance(raw, str) else raw
    except (json.JSONDecodeError, TypeError):
        return False
    return current == plan.pipeline_config


def build_evidence_package(
    *,
    project: dict,
    spec: TargetXSpecification | None,
    plan: ProductionPlan | None,
    open_reviews: list[ReviewCase],
    artifacts: dict[str, dict],
    output_results: dict[str, dict],
) -> EvidencePackage:
    """Evaluate product acceptance from durable current-run facts.

    Completion is intentionally stricter than the runtime's terminal status:
    the current execution config must match the compiled ProductionPlan and every
    required output must have succeeded in the current T2X run and resolve to a
    current indexed file. Optional-output failures may leave a run
    ``partially_completed`` without invalidating a target whose required outputs
    all passed.
    """
    status = str(project.get("status", "created"))
    required_outputs = plan.required_outputs if plan else []

    checks = {
        "production_plan_present": plan is not None,
        "target_spec_accepted": bool(spec and spec.accepted),
        "plan_matches_target_spec": bool(plan and spec and plan.target_spec_id == spec.id),
        "pipeline_matches_production_plan": _pipeline_matches_plan(project, plan),
        "execution_terminal": status in _TERMINAL_EXECUTION_STATUSES,
        "required_outputs_declared": bool(required_outputs),
        "required_outputs_succeeded": bool(required_outputs)
        and all(output_results.get(name, {}).get("status") == "succeeded" for name in required_outputs),
        "required_artifacts_present": bool(required_outputs)
        and all(_artifact_is_present(artifacts.get(name)) for name in required_outputs),
        "no_open_reviews": not open_reviews,
    }

    provenance: list[dict] = []
    if spec is not None:
        provenance.append(
            {
                "type": "target_spec",
                "id": spec.id,
                "revision": spec.revision,
                "target_type": spec.target_type,
            }
        )
    if plan is not None:
        provenance.append(
            {
                "type": "production_plan",
                "id": plan.id,
                "harness_id": plan.harness_id,
                "harness_version": plan.harness_version,
            }
        )

    failures = [name for name, passed in checks.items() if not passed]
    return EvidencePackage(
        project_id=str(project.get("id", "")),
        accepted=not failures,
        status=status,
        checks=checks,
        review_open_count=len(open_reviews),
        required_outputs=required_outputs,
        output_results=output_results,
        artifacts=artifacts,
        acceptance_failures=failures,
        provenance=provenance,
    )
