import { apiDelete, apiGet, apiPost, apiPut } from './client'

export interface VoiceAsset {
  id: string
  name: string
  description: string
  language: string
  ref_audio_path: string
  ref_text: string
  created_at?: string
  updated_at?: string
}

export function listVoices() {
  return apiGet<{ voices: VoiceAsset[] }>('/voices')
}

export function createVoice(voice: VoiceAsset) {
  return apiPost<{ ok: boolean; id: string }>('/voices', voice)
}

export function updateVoice(id: string, voice: Omit<VoiceAsset, 'id'>) {
  return apiPut<{ ok: boolean; id: string }>(`/voices/${id}`, voice)
}

export function deleteVoice(id: string) {
  return apiDelete<{ ok: boolean }>(`/voices/${id}`)
}
