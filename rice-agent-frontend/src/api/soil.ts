import { get } from '@/api/client'
import type { SoilFarmOption, SoilSamplePointListResponse, SoilSummaryResponse } from '@/types/soil'

function withQuery(path: string, params: Record<string, string | number | undefined>) {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== '') search.set(key, String(value))
  })
  const qs = search.toString()
  return qs ? `${path}?${qs}` : path
}

export function listSoilFarms(signal?: AbortSignal) {
  return get<SoilFarmOption[]>('/api/soil/farms', signal)
}

export function getSoilSummary(farmId: string, signal?: AbortSignal) {
  return get<SoilSummaryResponse>(
    withQuery('/api/soil/summary', { farm_id: farmId }),
    signal,
  )
}

export function listSoilSamplePoints(
  params: {
    farm_id: string
    field_id?: string | null
    match_status?: 'matched' | 'unmatched' | 'ambiguous'
    sort?: 'sample_code' | 'sampled_at_asc' | 'sampled_at_desc'
    limit?: number
    offset?: number
  },
  signal?: AbortSignal,
) {
  return get<SoilSamplePointListResponse>(
    withQuery('/api/soil/sample-points', {
      farm_id: params.farm_id,
      field_id: params.field_id || undefined,
      match_status: params.match_status,
      sort: params.sort,
      limit: params.limit ?? 50,
      offset: params.offset ?? 0,
    }),
    signal,
  )
}
