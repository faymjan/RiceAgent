import { post } from './client'

export type AgentToolKey = 'rgb_fertilization' | 'multispectral_fertilization' | 'satellite_fertilization' | 'cultivation' | 'phenology'
export type ExecutionFreshness = 'REUSE_ALLOWED' | 'FRESH_REQUIRED'
export type InputMode = 'rgb_single' | 'rgb_bands' | 'm3m_multiband' | 'm3m_bands' | 'satellite_auto_stac' | 'satellite_upload' | 'satellite_background' | 'cultivation_single' | 'cultivation_batch' | 'phenology_sync' | 'phenology_async'
export type ModeLifecycle = { mode: InputMode; native_supported: boolean; consumer_wiring: 'CONTROLLED' | 'PENDING_WRAPPER' | 'INTERNAL_ONLY'; execution_type: 'synchronous' | 'asynchronous'; runtime_status: 'UNKNOWN'; cancel_supported: boolean; available_actions: string[] }
export type SubmissionEnvelope = { contract_version?: '1.0'; tool: AgentToolKey; mode: InputMode; request_id: string; idempotency_key: string; execution_freshness: ExecutionFreshness; assets: Array<{ asset_id: string; role: 'image' | 'red' | 'green' | 'blue' | 'rededge' | 'nir' | 'boundary' }>; asset_group_ref?: string; scope: { farm_id?: string; season_id?: string; fields?: Array<{ field_id: string; effective_sampling_point_id?: string }>; aoi_ref?: string; geometry?: Record<string, unknown> }; parameters: Record<string, unknown>; parameter_source_ref?: string; expected_input_fingerprint?: string; previous_result_id?: string; upstream_result_ids?: string[]; cultivation_inputs?: { target_yield_kg_per_mu?: number; seed_purity_percent?: number; germination_rate_percent?: number; emergence_rate_percent?: number; thousand_grain_weight_g?: number; optimal_density_plants_m2?: number } }

export type AgentRouteExecutionStep = {
  step_id: string
  algorithm_key: string
  business_task_id?: string | null
  result_id?: string | null
  status: string
  warnings: string[]
  artifacts: Array<Record<string, unknown>>
}

export type AgentActionPlanContract = {
  plan_required: boolean
  plan_type: string
  runtime_status: 'STATIC' | 'LIVE_EXISTING_SUPPORT'
  steps: Array<{ step_key: string; user_label: string; status?: 'pending' | 'working' | 'complete' | 'blocked' | null }>
}

export type AgentOrchestrationCandidateTool = {
  tool_key: string
  user_label: string
  lifecycle?: ModeLifecycle[]
  missing_fields?: Array<{ field: string; source_hint: string; blocking: boolean }>
  data_source_label: string
  eligible: boolean
  reason_codes: string[]
}

export type AgentOrchestrationDecision = {
  contract_version?: '1.0'
  submitted?: boolean
  needs_confirmation?: boolean
  reuse_reason?: string
  result_readability?: 'NOT_REQUESTED' | 'READABLE' | 'UNREADABLE' | 'NOT_FOUND'
  artifact_readability?: 'UNKNOWN' | 'READABLE' | 'UNREADABLE'
  scope?: Record<string, unknown>
  input_fingerprint?: string | null
  task_ids?: string[]
  result_ids?: string[]
  decision_type: 'REUSE_EXISTING_RESULT' | 'EXECUTE_SELECTED_TOOL' | 'NEEDS_USER_CHOICE' | 'NO_ELIGIBLE_TOOL' | 'ANSWER_WITHOUT_TOOL' | 'READ_EXISTING_RESULT' | 'QUERY_STATUS' | 'INTENT_CONFLICT' | 'NOT_COMPOSABLE'
  explicit_tool_requested: boolean
  selected_tool?: string | null
  candidate_tools: AgentOrchestrationCandidateTool[]
  eligible_tools: string[]
  ineligible_tools: AgentOrchestrationCandidateTool[]
  decision_basis: string[]
  fresh_execution_required: boolean
  existing_result?: { result_id: string; task_id: string; tool_key: string; user_label: string } | null
  existing_result_candidates: Array<{ result_id: string; task_id: string; tool_key: string; user_label: string }>
  user_choice_required: boolean
  human_explanation: string
}

export type AgentRouteResponse = {
  task_type: string
  selected_algorithms: string[]
  eligibility: Array<{ algorithm_key: string; eligible: boolean; reason_codes: string[] }>
  execution_status: string
  execution_steps: AgentRouteExecutionStep[]
  task_ids: string[]
  result_ids: string[]
  warnings: string[]
  blocked_reasons: string[]
  answer: string
  safety_status: string
  orchestration_decision?: AgentOrchestrationDecision | null
  action_plan?: AgentActionPlanContract | null
}

export type AgentRouteRequest = {
  user_query: string
  farm_id?: string
  field_id?: string
  season_id?: string
  asset_ids: string[]
  requested_tool?: AgentToolKey
  execution_freshness?: ExecutionFreshness
  execution_preference?: 'PLAN_ONLY' | 'EXECUTE_IF_READY' | 'EXPLAIN_EXISTING_RESULT'
  context_snapshot?: Record<string, unknown>
  submission?: SubmissionEnvelope
}

export function serializeAgentRouteRequest(payload: AgentRouteRequest) {
  return { ...payload, asset_ids: [...payload.asset_ids], execution_preference: payload.execution_preference ?? 'PLAN_ONLY' }
}

export function routeWorkspaceAgentTask(payload: AgentRouteRequest): Promise<AgentRouteResponse> {
  return post<ReturnType<typeof serializeAgentRouteRequest>, AgentRouteResponse>(
    '/api/agent/algorithm-tools/route', serializeAgentRouteRequest(payload),
  )
}
