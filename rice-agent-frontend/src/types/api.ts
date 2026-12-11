// Types that mirror the rice-agent-backend v0.1 API schemas exactly.
// Do NOT change these to match frontend naming — the mapper in ruleAware.ts
// handles the translation to the frontend AnswerResult shape.

// ── Request ──────────────────────────────────────────────────────────────────

export interface RuleAwareRequest {
  question: string       // required, 1–2000 chars
  variety_id?: string
  region?: string
  season?: string
  top_k?: number         // 1–20, default 5
  answer_mode?: RuleAwareUiAnswerMode
  mode?: string
  context_mode?: ContextMode
  context_focus?: ContextFocus
  farm_id?: string
  field_id?: string
  season_id?: string
  asset_id?: string
  algorithm_task_id?: string
  registry_task_id?: string
  trusted_result_id?: string
  file_ids?: string[]
  web_evidence_results?: WebEvidenceResult[]
}

// ── Response ─────────────────────────────────────────────────────────────────

export interface ApiMatchedRule {
  rule_id: string
  category: string
  description: string
  risk_level: 'info' | 'warning' | 'high'
}

export interface ApiEvidenceItem {
  source_title?: string
  topic_name?: string
  section_path?: string
  score?: number
  content?: string
  [key: string]: unknown
}

export interface RuleCheckResponse {
  request_id: string
  matched_rules: ApiMatchedRule[]
  risk_tags: string[]
  warnings: string[]
  blocked_actions: string[]
  suggestions: string[]
  compliant: boolean
  violations: string[]
  rule_hits: unknown[]
}

export interface ApiAnalysisSummary {
  intent: string
  risk_assessment: string[]
  evidence_summary: string[]
  answer_strategy: string
}

export type RuleAwareUiAnswerMode = AnswerMode | 'instant' | 'thinking' | 'max' | string

export interface ApiAnswerSafetyViolation {
  violation_type: string
  message: string
  matched_text?: string | null
}

export interface ApiAnswerSafetyValidation {
  is_safe: boolean
  violations: ApiAnswerSafetyViolation[]
  sanitized_answer?: string | null
  added_warnings: string[]
  added_blocked_actions: string[]
}

export interface AlgorithmResultContextSummary {
  latest_task_id?: string | null
  algorithm_id?: string | null
  status: string
  finished_at?: string | null
  has_result: boolean
  has_trusted_result?: boolean
  result_id?: string | null
  trusted_result_id?: string | null
  result_summary?: Record<string, unknown> | string | null
  result_detail_path?: string | null
  result_detail_link?: string | null
  metrics?: Record<string, unknown> | null
  warnings: string[]
  risk_tags: string[]
  limitations?: string[] | null
  blocked_actions?: string[] | null
  result_files_count: number
  numeric_result_allowed: boolean
  review_required?: boolean
  message?: string | null
  error_message?: string | null
}

export interface AlgorithmContext {
  algorithm_result_summary?: AlgorithmResultContextSummary | null
}

export interface SoilSummaryContext {
  farm_id: string
  field_id?: string | null
  sample_count: number
  matched_count: number
  unmatched_count: number
  ambiguous_count: number
  metrics_summary: Record<string, unknown>
}

export type ChatFileKind = 'text' | 'table' | 'document' | 'pdf' | 'image' | 'unknown'
export type ChatFileSourceBoundary = 'session_upload_only'

export interface ChatFileTablePreview {
  columns: string[]
  rows: string[][]
  row_count: number
}

export interface ChatFileInfo {
  file_id: string
  file_name: string
  file_ext: string
  mime_type?: string | null
  size_bytes: number
  detected_file_kind: ChatFileKind
  text_preview: string
  table_preview?: ChatFileTablePreview | null
  file_summary: string
  warnings: string[]
  can_be_used_for_formal_prescription: false
  source_boundary: ChatFileSourceBoundary
}

export type ChatFileUploadResponse = ChatFileInfo

export interface ChatFileAnalyzeResponse extends ChatFileInfo {
  analysis_status?: 'available' | 'limited' | 'not_found'
}

export interface ChatFileContext {
  files: ChatFileInfo[]
  missing_file_ids: string[]
  warnings: string[]
  source_boundary: ChatFileSourceBoundary
  can_be_used_for_formal_prescription: false
}

export type ChatFileImportDraftTargetType =
  | 'auto'
  | 'fertilizer_record'
  | 'farm_operation_record'
  | 'soil_sample_record'
  | 'yield_record'
  | 'unknown'
export type ChatFileImportDraftStatus = 'draft' | 'needs_review' | 'confirmed_written'
export type ChatFileImportDraftConfirmStatus = 'confirmed_written'

export interface ChatFileImportDraftRequest {
  target_type?: ChatFileImportDraftTargetType
  farm_id?: string | null
  field_id?: string | null
  season_id?: string | null
}

export interface ChatFileImportDraft {
  draft_id: string
  file_id: string
  target_type: ChatFileImportDraftTargetType
  confidence: number
  status: ChatFileImportDraftStatus
  detected_columns: string[]
  field_mapping: Record<string, string>
  preview_rows: Record<string, string>[]
  missing_required_fields: string[]
  warnings: string[]
  can_write_business_record: false
  requires_user_confirmation: true
  source_boundary: ChatFileSourceBoundary
}

export interface ChatFileImportDraftConfirmRequest {
  farm_id: string
  field_id: string
  season_id: string
  rows?: Record<string, string>[]
  confirm_write: true
}

export interface ChatFileImportDraftConfirmRowResult {
  row_index: number
  status: 'created' | 'failed' | 'skipped'
  created_record_id?: string | null
  error?: string | null
}

export interface ChatFileImportDraftConfirmResponse {
  draft_id: string
  target_type: ChatFileImportDraftTargetType
  status: ChatFileImportDraftConfirmStatus
  created_count: number
  skipped_count: number
  failed_count: number
  created_record_ids: string[]
  row_results: ChatFileImportDraftConfirmRowResult[]
  warnings: string[]
  source_boundary: ChatFileSourceBoundary
}

export type SpeechMode = 'auto' | 'mandarin' | 'dialect'
export type SpeechDialect = 'default' | 'jiangsu' | 'shanghai' | 'sichuan' | 'cantonese' | 'other'

export interface SpeechTranscribeResponse {
  text: string
  provider: string
  speech_mode: SpeechMode
  dialect: SpeechDialect
  language: string
  confidence?: number | null
  warnings: string[]
}

export interface SpeechTranscribeOptions {
  speechMode?: SpeechMode
  dialect?: SpeechDialect
  language?: string
  signal?: AbortSignal
}

export type AgentPlanIntent =
  | 'general_qa'
  | 'farm_advice'
  | 'file_analysis'
  | 'algorithm_request'
  | 'result_explanation'
  | 'data_import_request'
  | 'web_research_request'
  | 'variety_parameter_query'
  | 'sowing_period_query'
  | 'cultivation_parameter_query'
  | 'unknown'

export type AgentPlanUsedContext = 'rag' | 'farm_context' | 'chat_files' | 'algorithm_context'
export type AgentActionType = 'frontend_event' | 'api_call' | 'route_link'
export type AgentActionRiskLevel = 'low' | 'medium' | 'high'
export type AgentActionId =
  | 'upload_file'
  | 'start_voice_input'
  | 'generate_import_draft'
  | 'confirm_import_draft'
  | 'view_farm_operation_records'
  | 'view_fertilizer_records'
  | 'open_farm_context_selector'
  | 'open_algorithm_task_center'
  | 'view_algorithm_task'
  | 'view_algorithm_result'
  | 'explain_algorithm_result'
  | 'ask_task_status'
  | 'back_to_rice_agent'
  | 'retry_without_rag'
  | 'switch_to_general_mode'
  | 'retry_with_knowledge_base'
  | 'switch_to_thinking_mode'
  | 'upload_reference_file'
  | 'register_as_source_candidate'
  | 'search_web_evidence'

export type WebEvidenceScope = 'agriculture' | 'policy' | 'market' | 'weather' | 'general'
export type WebEvidenceFreshness = 'recent' | 'any'
export type WebEvidenceCredibility = 'official' | 'academic' | 'media' | 'unknown'

export interface WebEvidenceSearchRequest {
  query: string
  scope?: WebEvidenceScope
  max_results?: number
  freshness?: WebEvidenceFreshness
  user_confirmed: boolean
}

export interface WebEvidenceResult {
  title: string
  url: string
  source_name: string
  published_at?: string | null
  snippet: string
  credibility: WebEvidenceCredibility
  used_for_answer: boolean
}

export interface WebEvidenceSearchResponse {
  query: string
  provider: string
  results: WebEvidenceResult[]
  warnings: string[]
  source_boundary: 'web_reference_only'
}

export interface AgentActionTarget {
  route?: string | null
  api?: string | null
  event?: string | null
}

export interface AlgorithmTaskPrefill {
  farm_id?: string | null
  field_id?: string | null
  season_id?: string | null
  asset_id?: string | null
  aoi_scope?: Record<string, unknown> | null
  date_range?: string | null
  start_date?: string | null
  end_date?: string | null
  sowing_date?: string | null
  transplanting_date?: string | null
  sowing_or_transplanting_date?: string | null
  source?: 'rice_agent' | string
  question?: string
  [key: string]: unknown
}

export interface AgentActionPayload {
  file_id?: string
  draft_id?: string
  target_type?: string
  algorithm_task_id?: string | null
  trusted_result_id?: string | null
  result_review_state?: 'trusted' | 'pending_review' | string
  algorithm_key?: string | null
  prefill?: AlgorithmTaskPrefill | null
  missing_inputs?: string[]
  query?: string
  scope?: WebEvidenceScope
  freshness?: WebEvidenceFreshness
  [key: string]: unknown
}

export interface AgentAction {
  action_id?: AgentActionId
  label?: string
  action_type?: AgentActionType
  enabled?: boolean
  requires_confirmation?: boolean
  target?: AgentActionTarget | null
  payload?: AgentActionPayload
  disabled_reason?: string | null
  risk_level?: AgentActionRiskLevel
  boundary_note?: string | null
}

export interface AgentPlan {
  intent: AgentPlanIntent
  confidence: number
  used_context: AgentPlanUsedContext[]
  missing_inputs: string[]
  recommended_next_actions: string[]
  agent_actions?: AgentAction[]
  should_ask_clarifying_question: boolean
  clarifying_question?: string | null
  answer_strategy: string
  risk_notes: string[]
  action_plan?: {
    plan_required: boolean
    plan_type: string
    runtime_status: 'STATIC' | 'LIVE_EXISTING_SUPPORT'
    steps: Array<{ step_key: string; user_label: string; status?: 'pending' | 'working' | 'complete' | 'blocked' | null }>
  }
}

export type LlmStatus = 'configured' | 'missing_api_key' | 'request_failed' | 'fallback_used' | 'fast_path'
export type AnswerScope = 'general' | 'regional' | 'farm_overview' | 'field'
export type RegionStatus = 'missing' | 'provided' | 'inferred'
export type ConfidenceLevel = 'low' | 'medium' | 'high'
export type ContextMode = 'general' | 'farm'
export type ContextFocus = 'farm_overview' | 'field' | 'multi_field' | 'asset' | 'algorithm_task'
export type AnswerMode = 'intelligent_qa' | 'cultivation_plan' | 'topdressing' | 'knowledge_search'

export interface AnswerBoundary {
  context_mode: ContextMode
  used_farm_context: boolean
  has_trusted_result: boolean
  trusted_result_id?: string | null
  algorithm_task_id?: string | null
  algorithm_key?: string | null
  task_status?: string | null
  numeric_result_allowed: boolean
  review_required: boolean
  blocked_actions?: string[] | null
  limitations?: string[] | null
  boundary_summary: string
  user_action_hint: string
  links?: {
    task_detail_path?: string | null
    result_detail_path?: string | null
    [key: string]: string | null | undefined
  } | null
}

export interface RuleAwareResponse {
  request_id: string
  answer: string
  evidence: ApiEvidenceItem[]
  matched_rules: ApiMatchedRule[]
  risk_tags: string[]
  warnings: string[]
  blocked_actions: string[]
  suggestions: string[]
  model: string
  tokens_used: number
  truncated?: boolean
  llm_finish_reason?: string | null
  answer_scope?: AnswerScope
  region_status?: RegionStatus
  confidence_level?: ConfidenceLevel
  missing_fields?: string[]
  can_generate_prescription?: boolean
  llm_status?: LlmStatus
  analysis_summary?: ApiAnalysisSummary
  context_mode?: ContextMode
  context_focus?: ContextFocus | null
  answer_mode?: RuleAwareUiAnswerMode
  context_pack_used?: boolean
  context_scope?: string | null
  context_guardrails?: Record<string, unknown> | null
  context_unavailable_sections?: string[]
  algorithm_context?: AlgorithmContext | null
  answer_boundary?: AnswerBoundary | null
  agent_plan?: AgentPlan | null
  chat_files?: ChatFileContext | null
  web_evidence_results?: WebEvidenceResult[]
  web_evidence_used?: boolean
  web_evidence_count?: number
  web_evidence_warnings?: string[]
  source_boundary?: 'web_reference_only' | string | null
  file_context_used?: boolean
  used_file_ids?: string[]
  file_warnings?: string[]
  soil_summary?: SoilSummaryContext | null
  safety_validation?: ApiAnswerSafetyValidation | null
  answer_safety_status?: string
  answer_violations?: string[]
  intent_route?: string | null
  question_type?: string | null
  intent_route_ms?: number
  algorithm_recommend_ms?: number
  search_ms?: number
  embedding_load_ms?: number
  llm_ms?: number
  total_ms?: number
  rag_degraded?: boolean
  degrade_reason?: string | null
  rule_check: RuleCheckResponse | null
  sources: unknown[]
}

// ── API error ─────────────────────────────────────────────────────────────────

export interface ApiError {
  detail?: string | { msg: string; type: string }[]
  [key: string]: unknown
}

// ── Search ───────────────────────────────────────────────────────────────────

export interface SearchRequest {
  query: string
  top_k?: number
  topic_no?: string | null
}

export interface SearchResponse {
  request_id: string
  results: ApiEvidenceItem[]
  total: number
}
