import { get, post, postForm } from '@/api/client'
import type {
  Farm,
  FarmCreate,
  Field,
  FieldCreate,
  GrowingSeason,
  GrowingSeasonCreate,
  ImageryAssetListResponse,
  ImageryAssetPublic,
  ImageryAssetUploadResponse,
  ImageryUploadPayload,
} from '@/types/imagery'

function appendOptional(formData: FormData, key: string, value: string | number | null | undefined) {
  if (value === null || value === undefined || value === '') return
  formData.append(key, String(value))
}

function withQuery(path: string, params: Record<string, string | undefined>) {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value) search.set(key, value)
  })
  const qs = search.toString()
  return qs ? `${path}?${qs}` : path
}

export function createFarm(payload: FarmCreate, signal?: AbortSignal) {
  return post<FarmCreate, Farm>('/api/imagery/farms', payload, signal)
}

export function listFarms(signal?: AbortSignal) {
  return get<Farm[]>('/api/imagery/farms', signal)
}

export function createField(payload: FieldCreate, signal?: AbortSignal) {
  return post<FieldCreate, Field>('/api/imagery/fields', payload, signal)
}

export function listFields(params: { farm_id?: string } = {}, signal?: AbortSignal) {
  return get<Field[]>(withQuery('/api/imagery/fields', params), signal)
}

export function createSeason(payload: GrowingSeasonCreate, signal?: AbortSignal) {
  return post<GrowingSeasonCreate, GrowingSeason>('/api/imagery/seasons', payload, signal)
}

export function listSeasons(
  params: { farm_id?: string; field_id?: string } = {},
  signal?: AbortSignal,
) {
  return get<GrowingSeason[]>(withQuery('/api/imagery/seasons', params), signal)
}

export function uploadImageryAsset(payload: ImageryUploadPayload, signal?: AbortSignal) {
  const formData = new FormData()
  formData.append('image', payload.image)
  if (payload.boundary) formData.append('boundary', payload.boundary)
  formData.append('farm_id', payload.farm_id)
  formData.append('field_id', payload.field_id)
  formData.append('season_id', payload.season_id)
  formData.append('asset_name', payload.asset_name)
  formData.append('crop', payload.crop)
  formData.append('capture_date', payload.capture_date)
  formData.append('sensor_type', payload.sensor_type)
  formData.append('file_type', payload.file_type)
  appendOptional(formData, 'variety_name', payload.variety_name)
  appendOptional(formData, 'growth_stage', payload.growth_stage)
  appendOptional(formData, 'created_by', payload.created_by)
  return postForm<ImageryAssetUploadResponse>('/api/imagery/assets/upload', formData, signal)
}

export function listImageryAssets(
  params: {
    farm_id?: string
    field_id?: string
    season_id?: string
    sensor_type?: string
    sort?: 'capture_date_desc' | 'capture_date_asc'
  } = {},
  signal?: AbortSignal,
) {
  return get<ImageryAssetListResponse>(withQuery('/api/imagery/assets', params), signal)
}

export function getImageryAsset(assetId: string, signal?: AbortSignal) {
  return get<ImageryAssetPublic>(`/api/imagery/assets/${encodeURIComponent(assetId)}`, signal)
}
