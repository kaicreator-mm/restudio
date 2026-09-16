"""vNext product APIs: target design, harnesses, reviews, rules, memory and evidence."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from restudio.contracts.vnext import (
    ProductionMemory,
    ProductionRule,
    ReviewCase,
    ReviewStatus,
    RuleProposal,
)
from restudio.deps import projects, vnext_store
from restudio.vnext.evidence import build_evidence_package
from restudio.vnext.harness import compile_plan, list_harnesses
from restudio.vnext.target_design import make_spec, new_session, refresh_session

router = APIRouter(prefix="/api/vnext", tags=["vnext"])


class StartDesign(BaseModel):
    source_kind: str | None = None
    source_path: str | None = None


class ChatBody(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class SelectTarget(BaseModel):
    proposal_id: str
    target_language: str | None = None
    audience: str | None = None
    purpose: str | None = None
    usage_context: str | None = None
    save_pipeline: bool = True


class ResolveReview(BaseModel):
    resolution: dict = Field(default_factory=dict)


class CreateRuleProposal(BaseModel):
    title: str
    condition: dict
    action: dict
    evidence_case_ids: list[str] = Field(default_factory=list)


@router.get("/harnesses")
def harnesses() -> dict:
    return {"harnesses": [harness.model_dump(mode="json") for harness in list_harnesses()]}


@router.post("/projects/{project_id}/target-design")
def start_target_design(project_id: str, body: StartDesign | None = None) -> dict:
    body = body or StartDesign()
    try:
        config = projects.get_config(project_id)
        projects.get_project(project_id)
    except (KeyError, ValueError):
        raise HTTPException(404, f"Project '{project_id}' not found")

    if body.source_kind:
        from restudio.contracts.segment import SourceKind

        try:
            kind = SourceKind(body.source_kind)
        except ValueError as exc:
            raise HTTPException(400, f"Unsupported source kind: {body.source_kind}") from exc
        path = body.source_path or ""
    elif config:
        kind, path = config.input.type, config.input.path
    else:
        from restudio.contracts.segment import SourceKind

        kind, path = SourceKind.VIDEO, body.source_path or ""

    session = new_session(project_id, kind, path)
    vnext_store.put_design(session)
    return session.model_dump(mode="json")


@router.get("/target-design/{design_id}")
def get_target_design(design_id: str) -> dict:
    session = vnext_store.get_design(design_id)
    if not session:
        raise HTTPException(404, "Target design session not found")
    return session.model_dump(mode="json")


@router.post("/target-design/{design_id}/chat")
def target_design_chat(design_id: str, body: ChatBody) -> dict:
    session = vnext_store.get_design(design_id)
    if not session:
        raise HTTPException(404, "Target design session not found")

    refresh_session(session, body.message)
    session.revision += 1
    session.updated_at = datetime.now(timezone.utc).isoformat()
    session.conversation.append(
        {
            "role": "assistant",
            "content": (
                "Intent updated. Proposal percentages are heuristic priorities, not model confidence. "
                "Choose or refine a Target X; critical fields remain explicit."
            ),
        }
    )
    vnext_store.put_design(session)
    return session.model_dump(mode="json")


@router.post("/target-design/{design_id}/select")
def select_target(design_id: str, body: SelectTarget) -> dict:
    session = vnext_store.get_design(design_id)
    if not session:
        raise HTTPException(404, "Target design session not found")

    try:
        spec = make_spec(
            session,
            body.proposal_id,
            target_language=body.target_language,
            audience=body.audience or session.intent.audience,
            purpose=body.purpose or session.intent.purpose,
            usage_context=body.usage_context or session.intent.usage_context,
        )
        config = projects.get_config(session.project_id)
        if config is None:
            raise ValueError("Project has no input configuration")
        plan, compiled = compile_plan(
            project_id=session.project_id,
            input_spec=config.input,
            spec=spec,
            glossary_id=config.glossary_id,
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc

    # Selecting a new accepted direction closes review cases that belonged to the
    # superseded direction. Otherwise old open reviews would permanently block
    # Evidence for a new Target X.
    vnext_store.supersede_open_reviews(
        session.project_id,
        superseded_by_spec_id=spec.id,
    )

    session.selected_proposal_ids = [body.proposal_id]
    session.specs.append(spec)
    session.revision += 1
    session.updated_at = datetime.now(timezone.utc).isoformat()
    vnext_store.put_design(session)
    vnext_store.put_spec(spec)
    vnext_store.put_plan(plan)

    # A new accepted Target/Plan invalidates all prior production acceptance for
    # the outputs this plan will regenerate. Physical files remain available for
    # diagnostics, but they cannot satisfy the new target's Evidence.
    projects.prepare_output_run(
        session.project_id,
        [output.format for output in compiled.enabled_t2x()],
    )
    projects.update_status(session.project_id, "configured")
    vnext_store.delete("evidence", session.project_id)

    if body.save_pipeline:
        projects.save_config(session.project_id, compiled)
    return {
        "spec": spec.model_dump(mode="json"),
        "plan": plan.model_dump(mode="json"),
        "pipeline": compiled.model_dump(mode="json"),
    }


@router.get("/reviews")
def reviews(project_id: str | None = None) -> dict:
    return {"reviews": [review.model_dump(mode="json") for review in vnext_store.list_reviews(project_id)]}


@router.post("/reviews/{review_id}/resolve")
def resolve_review(review_id: str, body: ResolveReview) -> dict:
    review = vnext_store.get("review_case", review_id, ReviewCase)
    if not review:
        raise HTTPException(404, "Review case not found")
    review.status = ReviewStatus.RESOLVED
    review.resolution = body.resolution
    review.resolved_at = datetime.now(timezone.utc).isoformat()
    vnext_store.put_review(review)

    memory = vnext_store.get_memory(review.project_id) or ProductionMemory(project_id=review.project_id)
    memory.corrections.append({"review_id": review.id, "resolution": body.resolution})
    memory.updated_at = datetime.now(timezone.utc).isoformat()
    vnext_store.put_memory(memory)
    return review.model_dump(mode="json")


@router.post("/rule-proposals")
def create_rule_proposal(body: CreateRuleProposal, project_id: str | None = None) -> dict:
    proposal = RuleProposal(
        id=f"rulep_{uuid4().hex[:12]}",
        project_id=project_id,
        title=body.title,
        condition=body.condition,
        action=body.action,
        evidence_case_ids=body.evidence_case_ids,
    )
    vnext_store.put_rule_proposal(proposal)
    return proposal.model_dump(mode="json")


@router.post("/rule-proposals/{proposal_id}/dry-run")
def dry_run_rule(proposal_id: str) -> dict:
    proposal = vnext_store.get("rule_proposal", proposal_id, RuleProposal)
    if not proposal:
        raise HTTPException(404, "Rule proposal not found")
    # Side-effect-free placeholder; real historical replay remains a later capability.
    return {
        "proposal_id": proposal_id,
        "would_change": 0,
        "side_effects": False,
        "status": "dry_run",
        "historical_replay": "not_implemented",
    }


@router.post("/rule-proposals/{proposal_id}/approve")
def approve_rule(proposal_id: str) -> dict:
    proposal = vnext_store.get("rule_proposal", proposal_id, RuleProposal)
    if not proposal:
        raise HTTPException(404, "Rule proposal not found")
    proposal.status = "approved"
    vnext_store.put_rule_proposal(proposal)

    rule = ProductionRule(
        id=f"rule_{uuid4().hex[:12]}",
        title=proposal.title,
        scope="project" if proposal.project_id else "global",
        project_id=proposal.project_id,
        condition=proposal.condition,
        action=proposal.action,
        source_proposal_id=proposal.id,
    )
    vnext_store.put_rule(rule)
    if rule.project_id:
        memory = vnext_store.get_memory(rule.project_id) or ProductionMemory(project_id=rule.project_id)
        if rule.id not in memory.rule_ids:
            memory.rule_ids.append(rule.id)
        memory.updated_at = datetime.now(timezone.utc).isoformat()
        vnext_store.put_memory(memory)
    return rule.model_dump(mode="json")


@router.get("/rules")
def rules(project_id: str | None = None) -> dict:
    return {"rules": [rule.model_dump(mode="json") for rule in vnext_store.list_rules(project_id)]}


@router.get("/projects/{project_id}/memory")
def memory(project_id: str) -> dict:
    obj = vnext_store.get_memory(project_id) or ProductionMemory(project_id=project_id)
    return obj.model_dump(mode="json")


@router.get("/projects/{project_id}/evidence")
def evidence(project_id: str) -> dict:
    try:
        project = projects.get_project(project_id)
    except (KeyError, ValueError):
        raise HTTPException(404, f"Project '{project_id}' not found")

    open_reviews = [
        review
        for review in vnext_store.list_reviews(project_id)
        if review.status == ReviewStatus.OPEN
    ]
    package = build_evidence_package(
        project=project,
        spec=vnext_store.get_latest_spec(project_id),
        plan=vnext_store.get_latest_plan(project_id),
        open_reviews=open_reviews,
        artifacts=projects.list_artifact_meta(project_id),
        output_results=projects.list_output_results(project_id),
    )
    vnext_store.put_evidence(package)
    return package.model_dump(mode="json")
