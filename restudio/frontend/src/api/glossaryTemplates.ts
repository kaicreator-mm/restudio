import type { GlossaryTemplate, UpdateGlossaryBody, UpsertTermBody } from '../types'
import { apiDelete, apiGet, apiPost, apiPut } from './client'

export function listGlossaries() {
  return apiGet<{ glossaries: GlossaryTemplate[] }>('/glossary')
}

export function getGlossary(id: string) {
  return apiGet<{ glossary: GlossaryTemplate | null; terms: { source: string; target: string; updated_at?: string }[] }>(`/glossary/${id}`)
}

export function createGlossary(body: {
  glossary_id: string
  name: string
  description?: string
  source_lang?: string
  target_lang?: string
}) {
  return apiPost<{ ok: boolean }>('/glossary', body)
}

export function updateGlossary(id: string, body: UpdateGlossaryBody) {
  return apiPut<{ ok: boolean }>(`/glossary/${id}`, body)
}

export function deleteGlossary(id: string) {
  return apiDelete<{ ok: boolean }>(`/glossary/${id}`)
}

export function upsertTerm(glossaryId: string, body: UpsertTermBody) {
  return apiPut<{ ok: boolean }>(`/glossary/${glossaryId}/term`, body)
}

export function deleteTerm(glossaryId: string, source: string) {
  return apiDelete<{ ok: boolean }>(`/glossary/${glossaryId}/term/${encodeURIComponent(source)}`)
}
