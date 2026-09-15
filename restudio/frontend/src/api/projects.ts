import type {
  ProjectMeta,
  ProjectDetail,
  ProjectStatus,
  ArtifactMeta,
  TranscriptData,
  PipelineConfig,
  CreateProjectBody,
  ProofreadSegmentBody,
  BulkSegmentUpdateBody,
} from '../types'
import { apiDelete, apiGet, apiPost, apiPut } from './client'

// --- Project CRUD -----------------------------------------------------------

export function listProjects() {
  return apiGet<{ projects: ProjectMeta[] }>('/projects')
}

export function getProject(id: string) {
  return apiGet<ProjectDetail>(`/projects/${id}`)
}

export function createProject(body: CreateProjectBody) {
  return apiPost<{ ok: boolean; project_id: string }>('/projects', body)
}

export function deleteProject(id: string) {
  return apiDelete<{ ok: boolean }>(`/projects/${id}`)
}

// --- Status -----------------------------------------------------------------

export function getProjectStatus(id: string) {
  return apiGet<ProjectStatus>(`/projects/${id}/status`)
}

// --- Config -----------------------------------------------------------------

export function saveConfig(id: string, config: PipelineConfig) {
  return apiPut<{ ok: boolean }>(`/projects/${id}/config`, config)
}

// --- Stage data & proofreading ----------------------------------------------

export function getStage(id: string, stage: string) {
  return apiGet<TranscriptData>(`/projects/${id}/stage/${stage}`)
}

export function updateSegment(
  projectId: string,
  stage: string,
  segmentId: string,
  body: ProofreadSegmentBody,
) {
  return apiPut<{ ok: boolean; segment_count: number }>(
    `/projects/${projectId}/stage/${stage}/segment/${segmentId}`,
    body,
  )
}

export function updateSegmentsBatch(
  projectId: string,
  stage: string,
  body: BulkSegmentUpdateBody,
) {
  return apiPut<{ ok: boolean; segment_count: number }>(
    `/projects/${projectId}/stage/${stage}/segments`,
    body,
  )
}

// --- Artifacts --------------------------------------------------------------

export function listArtifacts(id: string) {
  return apiGet<{ artifacts: Record<string, ArtifactMeta> }>(`/projects/${id}/artifacts`)
}

/** Returns the download URL for an artifact (no fetch — used in <a> tags). */
export function artifactDownloadUrl(projectId: string, format: string): string {
  return `/api/projects/${projectId}/artifacts/${encodeURIComponent(format)}/download`
}

// --- Rerun -------------------------------------------------------------------

export function rerunStage(projectId: string, stage: string) {
  return apiPost<{ ok: boolean; start_stage: string }>(
    `/projects/${projectId}/rerun`,
    { stage },
  )
}

// --- Cancel ------------------------------------------------------------------

export function cancelProjectRun(projectId: string) {
  return apiPost<{ ok: boolean; project_id: string }>(`/projects/${projectId}/cancel`)
}

// --- Diagnostics -------------------------------------------------------------

export function getProjectGlossaryTerms(projectId: string) {
  return apiGet<{ glossary_id: string | null; terms: Record<string, string> }>(
    `/projects/${projectId}/glossary-terms`,
  )
}

/** Returns the URL to download a zip of all artifacts. */
export function exportProjectUrl(projectId: string): string {
  return `/api/projects/${projectId}/export`
}
