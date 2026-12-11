import { del, get, patch, post } from '@/api/client'
import type {
  FarmOperationRecord,
  FarmOperationRecordCreate,
  FarmOperationRecordListResponse,
  FarmOperationRecordQuery,
  FarmOperationRecordUpdate,
} from '@/types/farmOperation'

function withQuery(path: string, params: Record<string, string | number | undefined>) {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== '') search.set(key, String(value))
  })
  const qs = search.toString()
  return qs ? `${path}?${qs}` : path
}

export function listFarmOperations(query: FarmOperationRecordQuery = {}, signal?: AbortSignal) {
  return get<FarmOperationRecordListResponse>(
    withQuery('/api/farm-operations', {
      farm_id: query.farm_id,
      field_id: query.field_id,
      season_id: query.season_id,
      operation_type: query.operation_type,
      date_from: query.date_from,
      date_to: query.date_to,
      limit: query.limit ?? 50,
      offset: query.offset ?? 0,
    }),
    signal,
  )
}

export function getFarmOperation(operationId: string, signal?: AbortSignal) {
  return get<FarmOperationRecord>(`/api/farm-operations/${encodeURIComponent(operationId)}`, signal)
}

export function createFarmOperation(payload: FarmOperationRecordCreate, signal?: AbortSignal) {
  return post<FarmOperationRecordCreate, FarmOperationRecord>('/api/farm-operations', payload, signal)
}

export function updateFarmOperation(
  operationId: string,
  payload: FarmOperationRecordUpdate,
  signal?: AbortSignal,
) {
  return patch<FarmOperationRecordUpdate, FarmOperationRecord>(
    `/api/farm-operations/${encodeURIComponent(operationId)}`,
    payload,
    signal,
  )
}

export function deleteFarmOperation(operationId: string, signal?: AbortSignal) {
  return del(`/api/farm-operations/${encodeURIComponent(operationId)}`, signal)
}
