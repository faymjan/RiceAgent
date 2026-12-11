import type { AgentToolKey, ExecutionFreshness, AgentOrchestrationDecision } from '@/api/agentRouting'

export type AgentAlgorithmCapability =
  | 'phenology_prediction'
  | 'cultivation_plan'
  | 'fertilizer_prescription_analysis'

export type AgentAlgorithmToolStatus =
  | 'ready_to_create_task'
  | 'data_insufficient'
  | 'existing_result_available'
  | 'existing_task_available'
  | 'task_failed'
  | 'registered_blocked'

export type AgentAlgorithmTaskStatus =
  | 'queued'
  | 'waiting_for_algorithm'
  | 'result_ingested'
  | 'failed'
  | 'cancelled'
  | 'running'
  | 'finished'
  | 'unknown'

export type CultivationSamplingStatus = 'BOUND_VALID' | 'MISSING' | 'INVALID' | 'AMBIGUOUS'

export interface CultivationFieldSelection {
  field_id: string
  effective_sampling_point_id?: string | null
}

export interface CultivationExecutionInputs {
  target_yield_kg_per_mu: number | null
  seed_purity_percent: number | null
  germination_rate_percent: number | null
  emergence_rate_percent: number | null
  thousand_grain_weight_g: number | null
  optimal_density_plants_m2?: number | null
}

export interface CultivationSampleValues {
  ph?: number | null
  organic_matter_g_kg?: number | null
  total_n_g_kg?: number | null
  alkali_hydrolyzable_n_mg_kg?: number | null
  available_p_mg_kg?: number | null
  available_k_mg_kg?: number | null
  total_p_g_kg?: number | null
  total_k_g_kg?: number | null
}

export interface CultivationSamplingCandidate {
  sampling_point_id: string
  sample_code: string
  sampled_at?: string | null
  source_file?: string | null
  confidence_level: string
  need_manual_review: boolean
  status: 'VALID' | 'INVALID'
  blocker_codes: string[]
  values: CultivationSampleValues
}

export interface CultivationSamplingOptionsResponse {
  farm_id: string
  field_id: string
  season_id: string
  current_binding_id?: string | null
  current_sampling_point_id?: string | null
  candidates: CultivationSamplingCandidate[]
}

export interface CultivationSamplingBindingUpsert {
  farm_id: string
  season_id: string
  effective_sampling_point_id: string
}

export interface CultivationSamplingBindingResponse {
  binding_id: string
  farm_id: string
  field_id: string
  season_id: string
  effective_sampling_point_id: string
  sample_code: string
  sampled_at?: string | null
  status: 'BOUND_VALID'
  updated_at: string
}

export interface CultivationFieldReadiness {
  field_id: string
  field_name: string
  effective_sampling_point_id?: string | null
  sample_code?: string | null
  sampled_at?: string | null
  binding_id?: string | null
  status: CultivationSamplingStatus
  eligible: boolean
  blocker_codes: string[]
  blocker_message: string
  sample_values?: CultivationSampleValues | null
  algorithm_input_snapshot?: Record<string, unknown> | null
}

export interface CultivationBatchPreflight {
  selected_count: number
  ready_count: number
  blocked_count: number
  blocked_fields: string[]
  can_submit: boolean
  fields: CultivationFieldReadiness[]
}

export interface CultivationChildTaskState {
  field_id: string
  effective_sampling_point_id: string
  registry_task_id: string
  result_id?: string | null
  status: string
  error_message?: string | null
}

export interface CultivationBatchState {
  batch_id: string
  parent_task_id: string
  farm_id: string
  season_id: string
  status: string
  selected_count: number
  ready_count: number
  blocked_count: number
  can_submit: boolean
  child_tasks: CultivationChildTaskState[]
}

export interface AgentAlgorithmScope {
  farm_id?: string | null
  field_id?: string | null
  season_id?: string | null
  aoi_scope?: Record<string, unknown> | null
}

export interface AgentAlgorithmDataAvailability {
  has_rgb_imagery?: boolean
  has_multispectral_imagery?: boolean
  has_satellite_imagery?: boolean
  has_aoi?: boolean
  has_soil_data?: boolean
  has_weather_data?: boolean
  has_cultivation_data?: boolean
}

export interface AgentAlgorithmNextAction {
  action_key: string
  title: string
  status: string
  description?: string
}

export interface AgentAlgorithmRecommendRequest {
  context_mode: 'farm'
  capability: AgentAlgorithmCapability
  requested_tool?: AgentToolKey
  execution_freshness?: ExecutionFreshness
  scope: AgentAlgorithmScope
  data_availability?: AgentAlgorithmDataAvailability | null
  selected_fields?: CultivationFieldSelection[]
  cultivation_inputs?: CultivationExecutionInputs | null
}

export interface AgentAlgorithmToolRecommendation {
  capability: AgentAlgorithmCapability
  orchestration_decision?: AgentOrchestrationDecision | null
  status: AgentAlgorithmToolStatus
  recommended_algorithm_key?: string | null
  display_name?: string | null
  product_capability?: string | null
  reason: string
  can_create_task: boolean
  existing_task_id?: string | null
  existing_result_id?: string | null
  numeric_result_allowed: boolean
  review_required: boolean
  blocked_actions: string[]
  limitations: string[]
  next_actions: AgentAlgorithmNextAction[]
  cultivation_preflight?: CultivationBatchPreflight | null
}

export interface AgentAlgorithmCreateTaskRequest {
  context_mode: 'farm'
  capability: AgentAlgorithmCapability
  algorithm_key?: string | null
  scope: AgentAlgorithmScope
  data_availability?: AgentAlgorithmDataAvailability | null
  source?: string | null
  metadata?: Record<string, unknown> | null
  selected_fields?: CultivationFieldSelection[]
  cultivation_inputs?: CultivationExecutionInputs | null
  idempotency_key?: string | null
}

export interface AgentAlgorithmCreateTaskResponse {
  registry_task_id?: string | null
  algorithm_key?: string | null
  algorithm_id?: string | null
  status: string
  message: string
  result_id?: string | null
  numeric_result_allowed: boolean
  blocked_actions: string[]
  limitations: string[]
  next_actions: AgentAlgorithmNextAction[]
  batch_id?: string | null
  child_tasks?: CultivationChildTaskState[]
  cultivation_preflight?: CultivationBatchPreflight | null
}

export interface AgentAlgorithmTaskState {
  registry_task_id: string
  algorithm_id?: string | null
  algorithm_key?: string | null
  status: AgentAlgorithmTaskStatus
  display_status: string
  message: string
  error_message?: string | null
  farm_id?: string | null
  field_id?: string | null
  season_id?: string | null
  created_at?: string | null
  updated_at?: string | null
  has_result?: boolean
  has_trusted_result?: boolean
  trusted_result_id?: string | null
  result_summary?: Record<string, unknown> | string | null
  result_detail_path?: string | null
  result_detail_link?: string | null
  result_id?: string | null
  can_explain_result: boolean
  numeric_result_allowed: boolean
  review_required: boolean
  blocked_actions: string[]
  limitations: string[]
  next_actions: AgentAlgorithmNextAction[]
  source?: string
}

export interface AgentAlgorithmTaskListResponse {
  items: AgentAlgorithmTaskState[]
  total: number
  limit: number
  offset: number
}
