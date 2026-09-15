from __future__ import annotations

import re
from uuid import uuid4

from restudio.contracts.segment import SourceKind
from restudio.contracts.vnext import HumanIntent, TargetDesignSession, TargetXProposal, TargetXSpecification


_TARGETS = [
    ("localized_video", "Localized training/video version", "High-value when the source should reach another language audience."),
    ("training_notes", "Training notes", "Useful for structured learning and later reference."),
    ("workshop_checklist", "Procedure / checklist", "Useful when the source contains repeatable procedural work."),
    ("article", "Article / blog", "Useful when long-form spoken knowledge deserves a readable durable form."),
    ("visual_summary", "Visual summary", "Useful when concepts or procedures benefit from concise visual communication."),
]


def analyze_source(source_kind: SourceKind, path: str = "") -> dict:
    return {
        "source_kind": source_kind.value,
        "path": path,
        "long_form_candidate": source_kind in {SourceKind.VIDEO, SourceKind.AUDIO},
        "analysis_mode": "metadata_first",
    }


def update_intent_from_chat(intent: HumanIntent, message: str) -> HumanIntent:
    """Conservative structured extraction.

    We infer purpose/audience cues but intentionally do not infer target language
    merely from an audience nationality. Critical target decisions remain explicit.
    """
    out = intent.model_copy(deep=True)
    m = message.strip()
    out.freeform_notes = (out.freeform_notes + "\n" + m).strip() if out.freeform_notes else m
    low = m.lower()
    if any(k in low for k in ("train", "training", "培训", "教学")):
        out.purpose = "training"
    if any(k in low for k in ("technician", "mechanic", "维修", "技师")):
        out.audience = "technician"
    if any(k in low for k in ("workshop", "维修厂", "现场")):
        out.usage_context = "workshop"
    # Only explicit language requests are extracted.
    explicit_lang = [
        (r"\bmy(?:-mm)?\b|burmese|缅语|缅文", "my-MM"),
        (r"\ben(?:-us|-gb)?\b|english|英语", "en"),
        (r"\bzh(?:-cn|-tw)?\b|chinese|中文", "zh-CN"),
    ]
    for pattern, lang in explicit_lang:
        if re.search(pattern, low, re.I):
            out.desired_language = lang
            if "desired_language" not in out.confirmed_fields:
                out.confirmed_fields.append("desired_language")
            break
    out.certainty = min(1.0, 0.35 + 0.15 * sum(bool(v) for v in (out.purpose, out.audience, out.usage_context, out.desired_language)))
    return out


def proposals_for(intent: HumanIntent, source_kind: SourceKind) -> list[TargetXProposal]:
    proposals: list[TargetXProposal] = []
    for i, (target, title, rationale) in enumerate(_TARGETS):
        score = 0.55
        if target == "localized_video" and intent.desired_language:
            score += 0.30
        if target in {"training_notes", "workshop_checklist"} and intent.purpose == "training":
            score += 0.25
        if target == "workshop_checklist" and intent.usage_context == "workshop":
            score += 0.15
        if target == "article" and source_kind in {SourceKind.VIDEO, SourceKind.AUDIO}:
            score += 0.10
        required: list[str] = []
        if target == "localized_video" and not intent.desired_language:
            required.append("target_language")
        proposals.append(TargetXProposal(
            id=f"proposal_{target}", target_type=target, title=title,
            rationale=rationale, score=min(score, 0.99),
            required_confirmations=required,
        ))
    return sorted(proposals, key=lambda p: p.score, reverse=True)


def new_session(project_id: str, source_kind: SourceKind, path: str = "") -> TargetDesignSession:
    intent = HumanIntent()
    return TargetDesignSession(
        id=f"design_{uuid4().hex[:12]}", project_id=project_id,
        source_summary=analyze_source(source_kind, path), intent=intent,
        proposals=proposals_for(intent, source_kind),
        unresolved_questions=["What is the primary purpose?", "Who will use the result?"],
    )


def make_spec(session: TargetDesignSession, proposal_id: str, **overrides) -> TargetXSpecification:
    proposal = next((p for p in session.proposals if p.id == proposal_id), None)
    if proposal is None:
        raise KeyError(f"Unknown target proposal: {proposal_id}")
    target_language = overrides.pop("target_language", session.intent.desired_language)
    return TargetXSpecification(
        id=f"spec_{uuid4().hex[:12]}",
        project_id=session.project_id,
        target_type=proposal.target_type,
        audience=overrides.pop("audience", session.intent.audience),
        purpose=overrides.pop("purpose", session.intent.purpose),
        usage_context=overrides.pop("usage_context", session.intent.usage_context),
        target_language=target_language,
        **overrides,
    )
