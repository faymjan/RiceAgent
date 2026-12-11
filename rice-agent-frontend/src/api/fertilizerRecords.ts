import { del, get, patch, post } from '@/api/client'
import type {
  FertilizerRecord,
  FertilizerRecordCreate,
  FertilizerRecordListResponse,
  FertilizerRecordQuery,
  FertilizerRecordUpdate,
} from '@/types/fertilizerRecord'

function withQuery(path: string, params: Record<string, string | number | undefined>) {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== '') search.set(key, String(value))
  })
  const qs = search.toString()
  return qs ? `${path}?${qs}` : path
}

export function listFertilizerRecords(query: FertilizerRecordQuery = {}, signal?: AbortSignal) {
  return get<FertilizerRecordListResponse>(
    withQuery('/api/fertilizer-records', {
      farm_id: query.farm_id,
      field_id: query.field_id,
      season_id: query.season_id,
      crop_stage: query.crop_stage,
      fertilizer_stage: query.fertilizer_stage,
      review_status: query.review_status,
      date_from: query.date_from,
      date_to: query.date_to,
      limit: query.limit ?? 50,
      offset: query.offset ?? 0,
    }),
    signal,
  )
}

export function getFertilizerRecord(fertilizerRecordId: string, signal?: AbortSignal) {
  return get<FertilizerRecord>(`/api/fertilizer-records/${encodeURIComponent(fertilizerRecordId)}`, signal)
}

export function createFertilizerRecord(payload: FertilizerRecordCreate, signal?: AbortSignal) {
  return post<FertilizerRecordCreate, FertilizerRecord>('/api/fertilizer-records', payload, signal)
}

export function updateFertilizerRecord(
  fertilizerRecordId: string,
  payload: FertilizerRecordUpdate,
  signal?: AbortSignal,
) {
  return patch<FertilizerRecordUpdate, FertilizerRecord>(
    `/api/fertilizer-records/${encodeURIComponent(fertilizerRecordId)}`,
    payload,
    signal,
  )
}

export function deleteFertilizerRecord(fertilizerRecordId: string, signal?: AbortSignal) {
  return del(`/api/fertilizer-records/${encodeURIComponent(fertilizerRecordId)}`, signal)
}
