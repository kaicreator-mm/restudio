"""vNext product APIs: target design, harnesses, reviews, rules, memory, evidence."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from restudio.contracts.vnext import (
    EvidencePackage,
    ProductionMemory,
    ProductionRule,
    ReviewCase,
    ReviewStatus,
    RuleProposal,
)
from restudio.deps import projects, vnext_store
from restudio.vnext.harness import compile_plan, list_harnesses
from restudio.vnext.target_design import make_spec, new_session, proposals_for, update_intent_from_chat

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
    save_pipeline: bool = False


class ResolveReview(BaseModel):
    resolution: dict = Field(default_factory=dict)


class CreateRuleProposal(BaseModel):
    title: str
    condition: dict
    action: dict
    evidence_case_ids: list[str] = Field(default_factory=list)


@router.get("/harnesses")
def harnesses() -> dict:
    return {"harnesses": [h.model_dump(mode="json") for h in list_harnesses()]}


@router.post("/projects/{project_id}/target-design")
def start_target_design(project_id: str, body: StartDesign = StartDesign()) -> dict:
    try:
        cfg = projects.get_config(project_id)
        meta = projects.get_project(project_id)
    except (KeyError, ValueError):
        raise HTTPException(404, f"Project '{project_id}' not found")
    if body.source_kind:
        from restudio.contracts.segment import SourceKind
        kind = SourceKind(body.source_kind)
        path = body.source_path or ""
    elif cfg:
        kind, path = cfg.input.type, cfg.input.path
    else:
        from restudio.contracts.segment import SourceKind
        kind, path = SourceKind.VIDEO, body.source_path or ""
    session = new_session(project_id, kind, path)
    vnext_store.put_design(session)
    return session.model_dump(mode="json")


@router.get("/target-design/{design_id}")
def get_target_design(design_id: str) -> dict:
    obj = vnext_store.get_design(design_id)
    if not obj:
        raise HTTPException(404, "Target design session not found")
    return obj.model_dump(mode="json")


@router.post("/target-design/{design_id}/chat")
def target_design_chat(design_id: str, body: ChatBody) -> dict:
    session = vnext_store.get_design(design_id)
    if not session:
        raise HTTPException(404, "Target design session not found")
    session.conversation.append({"role": "user", "content": body.message})
    session.intent = update_intent_from_chat(session.intent, body.message)
    from restudio.contracts.segment import SourceKind
    source_kind = SourceKind(session.source_summary.get("source_kind", "video"))
    session.proposals = proposals_for(session.intent, source_kind)
    session.revision += 1
    session.updated_at = datetime.now(timezone.utc).isoformat()
    session.conversation.append({
        "role": "assistant",
        "content": "Intent updated. Choose or refine a proposed Target X; critical fields remain explicit.",
    })
    vnext_store.put_design(session)
    return session.model_dump(mode="json")


@router.post("/target-design/{design_id}/select")
def select_target(design_id: str, body: SelectTarget) -> dict:
    session = vnext_store.get_design(design_id)
    if not session:
        raise HTTPException(404, "Target design session not found")
    try:
        spec = make_spec(
            session, body.proposal_id,
            target_language=body.target_language,
            audience=body.audience or session.intent.audience,
            purpose=body.purpose or session.intent.purpose,
            usage_context=body.usage_context or session.intent.usage_context,
        )
        cfg = projects.get_config(session.project_id)
        if cfg is None:
            raise ValueError("Project has no input configuration")
        plan, compiled = compile_plan(project_id=session.project_id, input_spec=cfg.input, spec=spec)
    except (KeyError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    # Selection produces a draft preview.  Only a separately accepted Target X
    # decision may replace the runnable project configuration.  This API has
    # no authenticated acceptance transition yet: fail closed rather than
    # treating a UI click or save_pipeline=True as production authorization.
    if body.save_pipeline and not spec.accepted:
        raise HTTPException(
            status_code=409,
            detail="An accepted Target X decision is required to arm a production pipeline",
        )
    session.selected_proposal_ids = [body.proposal_id]
    session.specs.append(spec)
    session.revision += 1
    vnext_store.put_design(session)
    vnext_store.put_spec(spec)
    vnext_store.put("production_plan", plan.id, plan, session.project_id)
    if body.save_pipeline:
        projects.save_config(session.project_id, compiled)
    return {"spec": spec.model_dump(mode="json"), "plan": plan.model_dump(mode="json"), "pipeline": compiled.model_dump(mode="json")}


@router.get("/reviews")
def reviews(project_id: str | None = None) -> dict:
    return {"reviews": [r.model_dump(mode="json") for r in vnext_store.list_reviews(project_id)]}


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
        id=f"rulep_{uuid4().hex[:12]}", project_id=project_id, title=body.title,
        condition=body.condition, action=body.action, evidence_case_ids=body.evidence_case_ids,
    )
    vnext_store.put_rule_proposal(proposal)
    return proposal.model_dump(mode="json")


@router.post("/rule-proposals/{proposal_id}/dry-run")
def dry_run_rule(proposal_id: str) -> dict:
    proposal = vnext_store.get("rule_proposal", proposal_id, RuleProposal)
    if not proposal:
        raise HTTPException(404, "Rule proposal not found")
    # Deliberately side-effect free. A later release can add historical replay.
    return {"proposal_id": proposal_id, "would_change": 0, "side_effects": False, "status": "dry_run"}


@router.post("/rule-proposals/{proposal_id}/approve")
def approve_rule(proposal_id: str) -> dict:
    proposal = vnext_store.get("rule_proposal", proposal_id, RuleProposal)
    if not proposal:
        raise HTTPException(404, "Rule proposal not found")
    proposal.status = "approved"
    vnext_store.put_rule_proposal(proposal)
    rule = ProductionRule(
        id=f"rule_{uuid4().hex[:12]}", title=proposal.title,
        scope="project" if proposal.project_id else "global",
        project_id=proposal.project_id, condition=proposal.condition, action=proposal.action,
        source_proposal_id=proposal.id,
    )
    vnext_store.put_rule(rule)
    if rule.project_id:
        memory = vnext_store.get_memory(rule.project_id) or ProductionMemory(project_id=rule.project_id)
        if rule.id not in memory.rule_ids:
            memory.rule_ids.append(rule.id)
        vnext_store.put_memory(memory)
    return rule.model_dump(mode="json")


@router.get("/rules")
def rules(project_id: str | None = None) -> dict:
    return {"rules": [r.model_dump(mode="json") for r in vnext_store.list_rules(project_id)]}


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
    open_reviews = [r for r in vnext_store.list_reviews(project_id) if r.status == ReviewStatus.OPEN]
    artifacts = projects.list_artifact_meta(project_id)
    status = project.get("status", "created")
    checks = {
        "execution_completed": status == "completed",
        "no_open_reviews": not open_reviews,
        "has_artifacts": bool(artifacts),
    }
    pkg = EvidencePackage(
        project_id=project_id,
        accepted=all(checks.values()),
        status=status,
        checks=checks,
        review_open_count=len(open_reviews),
        artifacts=artifacts,
    )
    vnext_store.put_evidence(pkg)
    return pkg.model_dump(mode="json")
