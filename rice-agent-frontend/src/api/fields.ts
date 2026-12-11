import { get } from '@/api/client'
import type { FieldDetail, FieldListResponse } from '@/types/fields'

function withQuery(path: string, params: Record<string, string | number | undefined>) {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== '') search.set(key, String(value))
  })
  const qs = search.toString()
  return qs ? `${path}?${qs}` : path
}

export function listPlatformFields(
  params: { farm_id?: string; limit?: number; offset?: number } = {},
  signal?: AbortSignal,
) {
  return get<FieldListResponse>(
    withQuery('/api/fields', {
      farm_id: params.farm_id,
      limit: params.limit ?? 100,
      offset: params.offset ?? 0,
    }),
    signal,
  )
}

export function getPlatformField(fieldId: string, signal?: AbortSignal) {
  return get<FieldDetail>(`/api/fields/${encodeURIComponent(fieldId)}`, signal)
}
