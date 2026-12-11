export type AgentContextScopeLevel = 'general' | 'farm' | 'field' | 'season' | string

export interface AgentContextScope {
  org_id?: string | null
  farm_id?: string | null
  field_id?: string | null
  season_id?: string | null
  scope_level?: AgentContextScopeLevel | null
  assignment_state?: string | null
  warnings?: string[] | null
}

export interface AgentContextFarmSummary {
  farm_id?: string | null
  farm_name?: string | null
  region?: string | null
  area_mu?: number | null
}

export interface AgentContextFieldSummary {
  field_id?: string | null
  field_name?: string | null
  area_mu?: number | null
  crop?: string | null
  soil_summary?: Record<string, unknown> | null
}

export interface AgentContextSoilSummary {
  available?: boolean | null
  latest_sampled_at?: string | null
  sample_count?: number | null
  key_indicators?: Record<string, number | null | undefined> | null
  trend_ready?: boolean | null
  warnings?: string[] | null
}

export interface AgentContextImageryAssetSummary {
  asset_id: string
  capture_date?: string | null
  sensor_type?: string | null
  farm_id?: string | null
  field_id?: string | null
  season_id?: string | null
  has_algorithm_task?: boolean | null
  has_result?: boolean | null
  result_id?: string | null
}

export interface AgentContextImagerySummary {
  available?: boolean | null
  latest_capture_date?: string | null
  asset_count?: number | null
  latest_assets?: AgentContextImageryAssetSummary[] | null
  warnings?: string[] | null
}

export interface AgentContextAlgorithmTaskSummary {
  task_id: string
  algorithm_id?: string | null
  status?: string | null
  farm_id?: string | null
  field_id?: string | null
  season_id?: string | null
  asset_id?: string | null
  result_id?: string | null
  has_result?: boolean | null
  numeric_result_allowed?: boolean | null
  warnings?: string[] | null
}

export interface AgentContextAlgorithmResultSummary {
  result_id: string
  task_id?: string | null
  algorithm_id?: string | null
  status?: string | null
  result_summary?: Record<string, unknown> | null
  metrics?: Record<string, unknown> | null
  warnings?: string[] | null
  risk_tags?: string[] | null
  numeric_result_allowed?: boolean | null
  result_files?: Record<string, unknown>[] | null
}

export interface AgentContextAlgorithmResultsSummary {
  available?: boolean | null
  latest_tasks?: AgentContextAlgorithmTaskSummary[] | null
  latest_results?: AgentContextAlgorithmResultSummary[] | null
  numeric_result_allowed?: boolean | null
  warnings?: string[] | null
}

export interface AgentContextGuardrails {
  can_generate_prescription?: boolean | null
  requires_result_id_for_numeric_result?: boolean | null
  blocked_actions?: string[] | null
  warnings?: string[] | null
}

export interface AgentContextPack {
  scope: AgentContextScope
  farm?: AgentContextFarmSummary | null
  field?: AgentContextFieldSummary | null
  soil?: AgentContextSoilSummary | null
  imagery?: AgentContextImagerySummary | null
  algorithm_results?: AgentContextAlgorithmResultsSummary | null
  agent_guardrails?: AgentContextGuardrails | null
  unavailable_sections?: string[] | null
}

export interface AgentContextPackParams {
  farm_id?: string
  field_id?: string
  season_id?: string
  include_soil?: boolean
  include_imagery?: boolean
  include_algorithm_results?: boolean
}
