export type FertilizerSourceType = 'manual' | 'imported' | 'algorithm_referenced' | 'expert_reviewed'
export type FollowedRecommendation = 'yes' | 'partial' | 'no' | 'unknown'

export interface FertilizerRecord {
  fertilizer_record_id: string
  org_id: string
  farm_id: string
  field_id: string
  season_id?: string | null
  crop: string
  crop_stage?: string | null
  application_date: string
  fertilizer_stage: string
  title?: string | null
  description?: string | null
  fertilizer_name: string
  fertilizer_type?: string | null
  nutrient_type?: string | null
  application_method?: string | null
  amount_value?: number | null
  amount_unit?: string | null
  area_applied_mu?: number | null
  total_amount?: number | null
  operator_name?: string | null
  weather_condition?: string | null
  field_condition?: string | null
  notes?: string | null
  related_algorithm_task_id?: string | null
  related_result_id?: string | null
  related_operation_id?: string | null
  followed_recommendation: FollowedRecommendation | string
  deviation_reason?: string | null
  source_type: FertilizerSourceType | string
  confidence_level: string
  review_status: string
  created_by: string
  created_at: string
  updated_by?: string | null
  updated_at: string
  deleted_at?: string | null
}

export interface FertilizerRecordCreate {
  farm_id: string
  field_id: string
  season_id?: string | null
  crop?: string
  crop_stage?: string | null
  application_date: string
  fertilizer_stage: string
  title?: string | null
  description?: string | null
  fertilizer_name: string
  fertilizer_type?: string | null
  nutrient_type?: string | null
  application_method?: string | null
  amount_value?: number | null
  amount_unit?: string | null
  area_applied_mu?: number | null
  total_amount?: number | null
  operator_name?: string | null
  weather_condition?: string | null
  field_condition?: string | null
  notes?: string | null
  related_algorithm_task_id?: string | null
  related_result_id?: string | null
  related_operation_id?: string | null
  followed_recommendation?: FollowedRecommendation
  deviation_reason?: string | null
  source_type?: FertilizerSourceType
  confidence_level?: string
  review_status?: string
}

export type FertilizerRecordUpdate = Partial<Omit<FertilizerRecordCreate, 'farm_id' | 'field_id'>>

export interface FertilizerRecordListResponse {
  items: FertilizerRecord[]
  total: number
  limit: number
  offset: number
}

export interface FertilizerRecordQuery {
  farm_id?: string
  field_id?: string
  season_id?: string
  crop_stage?: string
  fertilizer_stage?: string
  review_status?: string
  date_from?: string
  date_to?: string
  limit?: number
  offset?: number
}
