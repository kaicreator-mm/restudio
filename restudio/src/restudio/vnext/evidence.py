from __future__ import annotations

from restudio.contracts.vnext import (
    EvidencePackage,
    ProductionPlan,
    ReviewCase,
    TargetXSpecification,
)

_TERMINAL_EXECUTION_STATUSES = {"completed", "partially_completed"}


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
    every required output in the compiled ProductionPlan must have succeeded in
    the current T2X run and have a current indexed artifact. Optional-output
    failures may leave a run ``partially_completed`` without invalidating a
    target whose required outputs all passed.
    """
    status = str(project.get("status", "created"))
    required_outputs = plan.required_outputs if plan else []

    checks = {
        "production_plan_present": plan is not None,
        "target_spec_accepted": bool(spec and spec.accepted),
        "execution_terminal": status in _TERMINAL_EXECUTION_STATUSES,
        "required_outputs_declared": bool(required_outputs),
        "required_outputs_succeeded": bool(required_outputs)
        and all(output_results.get(name, {}).get("status") == "succeeded" for name in required_outputs),
        "required_artifacts_present": bool(required_outputs)
        and all(bool(artifacts.get(name, {}).get("path")) for name in required_outputs),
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
