import type { ProvidersResponse } from '../types'
import { apiGet } from './client'

export function getProviders() {
  return apiGet<ProvidersResponse>('/providers')
}

export function getPipelineSchema() {
  return apiGet<Record<string, unknown>>('/schema/pipeline')
}
