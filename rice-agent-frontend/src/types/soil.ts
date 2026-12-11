export interface SoilMetricSummary {
  min?: number | null
  mean?: number | null
  median?: number | null
  max?: number | null
  unit: string
}

export interface SoilSummaryResponse {
  farm_id: string
  field_id?: string | null
  sample_count: number
  matched_count: number
  unmatched_count: number
  ambiguous_count: number
  lon_min?: number | null
  lon_max?: number | null
  lat_min?: number | null
  lat_max?: number | null
  metrics_summary: Record<string, SoilMetricSummary>
}

export interface SoilFarmOption {
  farm_id: string
  farm_name: string
  sample_count: number
}

export interface SoilSamplePoint {
  id: string
  sample_id: string
  farm_id: string
  field_id?: string | null
  season_id?: string | null
  sampled_at?: string | null
  sample_code: string
  match_status: 'matched' | 'unmatched' | 'ambiguous'
  match_note?: string | null
  raw_code?: string | null
  admin_code_sample_id?: string | null
  lon: number
  lat: number
  ph?: number | null
  organic_matter_g_kg?: number | null
  alkali_hydrolyzable_n_mg_kg?: number | null
  available_k_mg_kg?: number | null
  available_p_mg_kg?: number | null
  organic_matter?: number | null
  available_n?: number | null
  available_p?: number | null
  available_k?: number | null
  total_n_g_kg?: number | null
  total_k_g_kg?: number | null
  total_p_g_kg?: number | null
  source_file?: string | null
  confidence_level: string
  need_manual_review: boolean
}

export interface SoilSamplePointListResponse {
  items: SoilSamplePoint[]
  total: number
  limit: number
  offset: number
  sort?: 'sample_code' | 'sampled_at_asc' | 'sampled_at_desc'
}
