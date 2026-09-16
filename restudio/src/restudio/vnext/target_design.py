from __future__ import annotations

import re
from uuid import uuid4

from restudio.contracts.segment import SourceKind
from restudio.contracts.vnext import HumanIntent, TargetDesignSession, TargetXProposal, TargetXSpecification


_TARGETS = [
    {
        "target_type": "localized_video",
        "title": "Localized technical/training video",
        "rationale": "High-value when the source must reach another language audience without losing technical meaning.",
        "expected_value": "Reusable localized video plus reviewable subtitle deliverable.",
        "effort": "high",
        "available": True,
    },
    {
        "target_type": "training_notes",
        "title": "Training notes",
        "rationale": "Useful for structured learning, facilitation and later reference.",
        "expected_value": "Durable structured learning material derived from the source.",
        "effort": "medium",
        "available": True,
    },
    {
        "target_type": "workshop_checklist",
        "title": "Procedure / checklist",
        "rationale": "Useful when the source contains repeatable procedural work, constraints or warnings.",
        "expected_value": "A compact operational aid for repeated execution.",
        "effort": "medium",
        "available": True,
    },
    {
        "target_type": "article",
        "title": "Article / blog",
        "rationale": "Useful when long-form spoken knowledge deserves a readable durable form.",
        "expected_value": "Searchable, readable long-form content faithful to the source.",
        "effort": "medium",
        "available": True,
    },
    {
        "target_type": "visual_summary",
        "title": "Visual summary",
        "rationale": "Useful when concepts or procedures benefit from concise visual communication.",
        "expected_value": "A visual communication artifact grounded in the source.",
        "effort": "high",
        "available": False,
        "unavailable_reason": "Formula visual-production execution is not wired into the v0.3.0 runtime yet.",
    },
]


def analyze_source(source_kind: SourceKind, path: str = "") -> dict:
    return {
        "source_kind": source_kind.value,
        "path": path,
        "long_form_candidate": source_kind in {SourceKind.VIDEO, SourceKind.AUDIO},
        "analysis_mode": "metadata_first",
    }


def _intent_certainty(intent: HumanIntent) -> float:
    populated = sum(
        bool(value)
        for value in (intent.purpose, intent.audience, intent.usage_context, intent.desired_language)
    )
    return min(1.0, 0.35 + 0.15 * populated)


def _unresolved_questions(intent: HumanIntent) -> list[str]:
    questions: list[str] = []
    if not intent.purpose:
        questions.append("What is the primary purpose of the downstream content?")
    if not intent.audience:
        questions.append("Who will use the result?")
    if not intent.usage_context:
        questions.append("Where or how will the result be used?")
    return questions


def update_intent_from_chat(intent: HumanIntent, message: str) -> HumanIntent:
    """Conservative structured extraction from a user message.

    Purpose/audience/context cues may be inferred as working state, but target
    language is extracted only from an explicit language request. Audience
    nationality is never treated as a language choice.
    """
    out = intent.model_copy(deep=True)
    text = message.strip()
    out.freeform_notes = (out.freeform_notes + "\n" + text).strip() if out.freeform_notes else text
    low = text.lower()

    if any(key in low for key in ("train", "training", "培训", "教学")):
        out.purpose = "training"
    if any(key in low for key in ("technician", "mechanic", "维修", "技师")):
        out.audience = "technician"
    if any(key in low for key in ("workshop", "维修厂", "现场")):
        out.usage_context = "workshop"

    explicit_lang = [
        (r"\bmy(?:-mm)?\b|burmese|缅语|缅文", "my-MM"),
        (r"\ben(?:-us|-gb)?\b|english|英语", "en"),
        (r"\bzh(?:-cn|-tw)?\b|chinese|中文", "zh-CN"),
    ]
    for pattern, language in explicit_lang:
        if re.search(pattern, low, re.I):
            out.desired_language = language
            if "desired_language" not in out.confirmed_fields:
                out.confirmed_fields.append("desired_language")
            break

    out.certainty = _intent_certainty(out)
    return out


def proposals_for(intent: HumanIntent, source_kind: SourceKind) -> list[TargetXProposal]:
    """Return transparent heuristic *priority*, not model confidence."""
    proposals: list[TargetXProposal] = []
    for target in _TARGETS:
        target_type = str(target["target_type"])
        score = 0.55
        if target_type == "localized_video" and intent.desired_language:
            score += 0.30
        if target_type in {"training_notes", "workshop_checklist"} and intent.purpose == "training":
            score += 0.25
        if target_type == "workshop_checklist" and intent.usage_context == "workshop":
            score += 0.15
        if target_type == "article" and source_kind in {SourceKind.VIDEO, SourceKind.AUDIO}:
            score += 0.10

        available = bool(target.get("available", True))
        unavailable_reason = target.get("unavailable_reason")
        if target_type == "localized_video" and source_kind != SourceKind.VIDEO:
            available = False
            unavailable_reason = "The current dubbed-video renderer requires a video source."
        if not available:
            score = min(score, 0.35)

        required: list[str] = []
        if target_type == "localized_video" and not intent.desired_language:
            required.append("target_language")

        proposals.append(
            TargetXProposal(
                id=f"proposal_{target_type}",
                target_type=target_type,
                title=str(target["title"]),
                rationale=str(target["rationale"]),
                score=min(score, 0.99),
                expected_value=str(target["expected_value"]),
                estimated_effort=target["effort"],
                required_confirmations=required,
                available=available,
                unavailable_reason=unavailable_reason,
            )
        )
    return sorted(proposals, key=lambda proposal: (proposal.available, proposal.score), reverse=True)


def new_session(project_id: str, source_kind: SourceKind, path: str = "") -> TargetDesignSession:
    intent = HumanIntent()
    return TargetDesignSession(
        id=f"design_{uuid4().hex[:12]}",
        project_id=project_id,
        source_summary=analyze_source(source_kind, path),
        intent=intent,
        proposals=proposals_for(intent, source_kind),
        unresolved_questions=_unresolved_questions(intent),
    )


def refresh_session(session: TargetDesignSession, message: str) -> TargetDesignSession:
    """Apply one chat turn and consistently refresh all derived target-design state."""
    session.conversation.append({"role": "user", "content": message})
    session.intent = update_intent_from_chat(session.intent, message)
    source_kind = SourceKind(session.source_summary.get("source_kind", "video"))
    session.proposals = proposals_for(session.intent, source_kind)
    session.unresolved_questions = _unresolved_questions(session.intent)
    return session


def make_spec(session: TargetDesignSession, proposal_id: str, **overrides) -> TargetXSpecification:
    proposal = next((item for item in session.proposals if item.id == proposal_id), None)
    if proposal is None:
        raise KeyError(f"Unknown target proposal: {proposal_id}")
    if not proposal.available:
        raise ValueError(proposal.unavailable_reason or f"Target {proposal.target_type!r} is not executable")

    requested_language = overrides.pop("target_language", None)
    target_language = requested_language or session.intent.desired_language
    if "target_language" in proposal.required_confirmations and not target_language:
        raise ValueError("Target language must be explicitly confirmed for localized video")

    return TargetXSpecification(
        id=f"spec_{uuid4().hex[:12]}",
        project_id=session.project_id,
        target_type=proposal.target_type,
        audience=overrides.pop("audience", session.intent.audience),
        purpose=overrides.pop("purpose", session.intent.purpose),
        usage_context=overrides.pop("usage_context", session.intent.usage_context),
        target_language=target_language,
        accepted=True,
        **overrides,
    )
