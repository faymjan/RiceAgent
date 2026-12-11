import type { SoilSummaryResponse } from '@/types/soil'

export interface FieldListItem {
  id: string
  farm_id: string
  field_code?: string | null
  name: string
  area_mu?: number | null
  centroid_lon?: number | null
  centroid_lat?: number | null
  has_boundary: boolean
  need_manual_review: boolean
}

export interface FieldListResponse {
  items: FieldListItem[]
  total: number
  limit: number
  offset: number
}

export interface FieldDetail extends FieldListItem {
  org_id: string
  boundary_geojson?: string | null
  source_file?: string | null
  source_layer?: string | null
  soil_summary: SoilSummaryResponse
  created_at: string
  updated_at: string
}
