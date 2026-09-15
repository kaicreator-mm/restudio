import type { GlossaryTerm, UpsertTermBody } from '../types'
import { apiDelete, apiGet, apiPut } from './client'

export function listGlossaryTerms(glossaryId: string) {
  return apiGet<{ terms: GlossaryTerm[] }>(`/glossary/${glossaryId}`)
}

export function upsertGlossaryTerm(glossaryId: string, body: UpsertTermBody) {
  return apiPut<{ ok: boolean }>(`/glossary/${glossaryId}/term`, body)
}

export function deleteGlossaryTerm(glossaryId: string, source: string) {
  return apiDelete<{ ok: boolean }>(
    `/glossary/${glossaryId}/term/${encodeURIComponent(source)}`,
  )
}
