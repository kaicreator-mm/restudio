"""Glossary REST routes (quality infrastructure — active management + writeback)."""

from __future__ import annotations

from fastapi import APIRouter, Query
from pydantic import BaseModel

from restudio.contracts.glossary_template import GlossaryTemplate
from restudio.deps import glossaries

router = APIRouter(prefix="/api/glossary", tags=["glossary"])


class CreateGlossary(BaseModel):
    glossary_id: str
    name: str
    description: str = ""
    source_lang: str = ""
    target_lang: str = ""


class UpdateGlossary(BaseModel):
    name: str
    description: str = ""
    source_lang: str = ""
    target_lang: str = ""


class Term(BaseModel):
    source: str
    target: str
    target_lang: str = ""  # '' = language-neutral (applies to every target language)


@router.get("")
def list_glossaries() -> dict:
    """List all reusable glossary dictionaries."""
    return {"glossaries": glossaries.list_all()}


@router.post("")
def create(body: CreateGlossary) -> dict:
    glossaries.create(
        GlossaryTemplate(
            id=body.glossary_id,
            name=body.name,
            description=body.description,
            source_lang=body.source_lang,
            target_lang=body.target_lang,
        )
    )
    return {"ok": True}


@router.get("/{glossary_id}")
def get_glossary(glossary_id: str) -> dict:
    meta = glossaries.get(glossary_id)
    return {
        "glossary": meta.model_dump() if meta else None,
        "terms": glossaries.list_terms(glossary_id),
    }


@router.put("/{glossary_id}")
def update_glossary(glossary_id: str, body: UpdateGlossary) -> dict:
    glossaries.update_meta(
        GlossaryTemplate(
            id=glossary_id,
            name=body.name,
            description=body.description,
            source_lang=body.source_lang,
            target_lang=body.target_lang,
        )
    )
    return {"ok": True}


@router.delete("/{glossary_id}")
def delete_glossary(glossary_id: str) -> dict:
    glossaries.delete(glossary_id)
    return {"ok": True}


@router.put("/{glossary_id}/term")
def upsert_term(glossary_id: str, term: Term) -> dict:
    """Used for BOTH manual pre-seeding and proofreading writeback.

    ``target_lang`` scopes the term to one target language; empty means the
    term applies to every target language (e.g. brand names kept as-is).
    """
    glossaries.upsert_term(glossary_id, term.source, term.target, term.target_lang)
    return {"ok": True}


@router.delete("/{glossary_id}/term/{source}")
def delete_term(glossary_id: str, source: str, target_lang: str = Query(default="")) -> dict:
    glossaries.delete_term(glossary_id, source, target_lang)
    return {"ok": True}
