import { apiGet, apiPost } from './client'
import type { EvidencePackage, TargetDesignSession, TargetSelectionResult } from '../types'

export function startTargetDesign(projectId: string): Promise<TargetDesignSession> {
  return apiPost(`/vnext/projects/${encodeURIComponent(projectId)}/target-design`, {})
}

export function getTargetDesign(id: string): Promise<TargetDesignSession> {
  return apiGet(`/vnext/target-design/${encodeURIComponent(id)}`)
}

export function sendTargetChat(id: string, message: string): Promise<TargetDesignSession> {
  return apiPost(`/vnext/target-design/${encodeURIComponent(id)}/chat`, { message })
}

export function selectTarget(
  id: string,
  proposalId: string,
  targetLanguage?: string,
): Promise<TargetSelectionResult> {
  return apiPost(`/vnext/target-design/${encodeURIComponent(id)}/select`, {
    proposal_id: proposalId,
    target_language: targetLanguage || null,
    // Selection is a draft preview, not authorization to arm /ws/run.
    save_pipeline: false,
  })
}

export function getEvidence(projectId: string): Promise<EvidencePackage> {
  return apiGet(`/vnext/projects/${encodeURIComponent(projectId)}/evidence`)
}
