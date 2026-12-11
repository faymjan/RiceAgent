export interface Farm {
  farm_id: string
  org_id: string
  farm_name: string
  region_code?: string | null
  region_name?: string | null
  owner_user_id?: string | null
  bbox?: Record<string, unknown> | null
  crs?: string | null
  created_at: string
  updated_at: string
}

export interface FarmCreate {
  org_id?: string
  farm_name: string
  region_code?: string | null
  region_name?: string | null
  owner_user_id?: string | null
}

export interface Field {
  field_id: string
  farm_id: string
  field_name: string
  field_code?: string | null
  area_mu?: number | null
  bbox?: Record<string, unknown> | null
  crs?: string | null
  soil_type?: string | null
  irrigation_type?: string | null
  created_at: string
  updated_at: string
}

export interface FieldCreate {
  farm_id: string
  field_name: string
  field_code?: string | null
  area_mu?: number | null
  soil_type?: string | null
  irrigation_type?: string | null
}

export interface GrowingSeason {
  cultivation_method?: string | null
  season_id: string
  farm_id: string
  field_id: string
  season_name?: string | null
  year: number
  crop: string
  variety_name?: string | null
  sowing_date?: string | null
  transplanting_date?: string | null
  harvest_date?: string | null
  target_yield_kg_per_mu?: number | null
  created_at: string
  updated_at: string
}

export interface GrowingSeasonCreate {
  farm_id: string
  field_id: string
  season_name?: string | null
  year: number
  crop?: string
  variety_name?: string | null
  sowing_date?: string | null
  transplanting_date?: string | null
  harvest_date?: string | null
  target_yield_kg_per_mu?: number | null
}

export interface ImageryAsset {
  asset_id: string
  farm_id: string
  field_id: string
  season_id: string
  asset_name: string
  crop: string
  variety_name?: string | null
  growth_stage?: string | null
  capture_date: string
  sensor_type: string
  file_type: string
  file_size: number
  file_hash: string
  storage_backend: string
  bbox?: Record<string, unknown> | null
  crs?: string | null
  resolution?: Record<string, unknown> | null
  band_info?: Record<string, unknown> | null
  quality_status: string
  quality_notes?: string | null
  analysis_status: string
  duplicate_of_asset_id?: string | null
  is_duplicate: boolean
  algorithm_task_id?: string | null
  result_id?: string | null
  has_algorithm_task?: boolean
  has_result?: boolean
  created_by?: string | null
  created_at: string
  updated_at: string
}

export interface ImageryAssetPublic {
  asset_id: string
  farm_id: string
  field_id: string
  season_id: string
  asset_name: string
  crop: string
  variety_name?: string | null
  growth_stage?: string | null
  capture_date: string
  sensor_type: string
  asset_type?: string
  source_type?: string
  sensor_model?: string
  processing_level?: string
  provenance_status?: string
  source_origin_status?: string
  modality_confirmed?: boolean | null
  scientific_validation_status?: string
  multispectral_composite?: boolean | null
  usage_rights?: string
  file_type: string
  file_size: number
  file_hash: string
  bbox?: Record<string, unknown> | null
  crs?: string | null
  quality_status: string
  analysis_status: string
  duplicate_of_asset_id?: string | null
  is_duplicate: boolean
  created_by?: string | null
  algorithm_task_id?: string | null
  result_id?: string | null
  has_algorithm_task?: boolean
  has_result?: boolean
  created_at: string
  updated_at: string
}

export interface ImageryAssetListResponse {
  assets: ImageryAssetPublic[]
  total: number
}

export interface ImageryUploadPayload {
  image: File
  boundary?: File | null
  farm_id: string
  field_id: string
  season_id: string
  asset_name: string
  crop: string
  variety_name?: string | null
  growth_stage?: string | null
  capture_date: string
  sensor_type: string
  file_type: string
  created_by?: string | null
}

export type ImageryAssetUploadResponse = ImageryAsset
