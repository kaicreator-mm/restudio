import type { PipelineTemplate } from '../types'
import { apiDelete, apiGet, apiPost, apiPut } from './client'

// Backend router prefix is /api/pipeline-templates; the client prepends /api (B5).
const BASE = '/pipeline-templates'

export function listPipelineTemplates() {
  return apiGet<{ templates: Omit<PipelineTemplate, 'x2t' | 't2t' | 't2x' | 'pause_after_x2t'>[] }>(BASE)
}

export function getPipelineTemplate(id: string) {
  return apiGet<{ template: PipelineTemplate }>(`${BASE}/${id}`)
}

export function createPipelineTemplate(body: { id: string; name: string; description?: string }) {
  return apiPost<{ ok: boolean; id: string }>(BASE, body)
}

export function updatePipelineTemplate(template: PipelineTemplate) {
  return apiPut<{ ok: boolean }>(`${BASE}/${template.id}`, template)
}

export function deletePipelineTemplate(id: string) {
  return apiDelete<{ ok: boolean }>(`${BASE}/${id}`)
}
