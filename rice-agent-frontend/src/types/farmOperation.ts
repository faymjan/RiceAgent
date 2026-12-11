export type FarmOperationSourceType = 'manual' | 'imported' | 'algorithm_suggested' | 'expert_reviewed'

export interface FarmOperationRecord {
  operation_id: string
  org_id: string
  farm_id: string
  field_id: string
  season_id?: string | null
  crop: string
  crop_stage?: string | null
  operation_type: string
  operation_date: string
  title: string
  description?: string | null
  operation_method?: string | null
  materials_used?: string | null
  target_problem?: string | null
  observed_condition?: string | null
  weather_condition?: string | null
  area_affected_mu?: number | null
  operator_name?: string | null
  attachments_summary?: string | null
  source_type: FarmOperationSourceType | string
  related_algorithm_task_id?: string | null
  related_result_id?: string | null
  related_source_id?: string | null
  confidence_level: string
  review_status: string
  created_by: string
  created_at: string
  updated_by?: string | null
  updated_at: string
}

export interface FarmOperationRecordCreate {
  farm_id: string
  field_id: string
  season_id?: string | null
  crop?: string
  crop_stage?: string | null
  operation_type: string
  operation_date: string
  title: string
  description?: string | null
  operation_method?: string | null
  materials_used?: string | null
  target_problem?: string | null
  observed_condition?: string | null
  weather_condition?: string | null
  area_affected_mu?: number | null
  operator_name?: string | null
  attachments_summary?: string | null
  source_type?: FarmOperationSourceType
  related_algorithm_task_id?: string | null
  related_result_id?: string | null
  related_source_id?: string | null
  confidence_level?: string
  review_status?: string
}

export type FarmOperationRecordUpdate = Partial<Omit<FarmOperationRecordCreate, 'farm_id' | 'field_id'>>

export interface FarmOperationRecordListResponse {
  items: FarmOperationRecord[]
  total: number
  limit: number
  offset: number
}

export interface FarmOperationRecordQuery {
  farm_id?: string
  field_id?: string
  season_id?: string
  operation_type?: string
  date_from?: string
  date_to?: string
  limit?: number
  offset?: number
}
