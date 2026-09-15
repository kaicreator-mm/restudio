import { apiGet, apiPost } from './client'

export interface RunInfo {
  run_id: string
  project_id: string
  status: string
}

export function listRuns() {
  return apiGet<{ runs: RunInfo[] }>('/runs')
}

export function getQueue() {
  return apiGet<{ active: RunInfo | null; queued: RunInfo[] }>('/queue')
}

export function cancelRun(runId: string) {
  return apiPost<{ ok: boolean }>(`/runs/${runId}/cancel`)
}
