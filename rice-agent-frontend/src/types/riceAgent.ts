import type { AgentPlan, ChatFileContext, WebEvidenceResult } from '@/types/api'

export interface EvidenceItem {
  source_title: string
  topic_name: string
  section_path: string
  score: number
  content: string
  page_start?: number | null
  page_end?: number | null
  citation_capability?: string | null
}

export interface MatchedRule {
  id: string
  name: string
  desc: string
  level: 'warning' | 'block' | 'info'
}

export interface AnalysisSummary {
  intent: string
  risk_assessment: string[]
  evidence_summary: string[]
  answer_strategy: string
}

export interface AnswerSafetyViolation {
  violation_type: string
  message: string
  matched_text?: string | null
}

export interface AnswerSafetyValidation {
  is_safe: boolean
  violations: AnswerSafetyViolation[]
  sanitized_answer?: string | null
  added_warnings: string[]
  added_blocked_actions: string[]
}

export type LlmStatus = 'configured' | 'missing_api_key' | 'request_failed' | 'fallback_used' | 'fast_path'
export type AnswerScope = 'general' | 'regional' | 'farm_overview' | 'field'
export type RegionStatus = 'missing' | 'provided' | 'inferred'
export type ConfidenceLevel = 'low' | 'medium' | 'high'
export type ContextMode = 'general' | 'farm'
export type ContextFocus = 'farm_overview' | 'field' | 'multi_field' | 'asset' | 'algorithm_task'
export type AnswerMode = 'intelligent_qa' | 'cultivation_plan' | 'topdressing' | 'knowledge_search'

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

export interface ChartDataItem {
  label: string
  value: number
}

export interface ChartData {
  title: string
  unit?: string
  items: ChartDataItem[]
}

export interface AnswerResult {
  answer: string
  suggestions: string[]
  warnings: string[]
  risk_tags: string[]
  matched_rules: MatchedRule[]
  blocked_actions: string[]
  compliant: boolean
  model: string
  topic_summary: string
  chartData?: ChartData
  analysisSummary?: AnalysisSummary
  llmStatus?: LlmStatus
  truncated?: boolean
  llmFinishReason?: string | null
  answerScope?: AnswerScope
  regionStatus?: RegionStatus
  confidenceLevel?: ConfidenceLevel
  missingFields?: string[]
  canGeneratePrescription?: boolean
  contextMode?: ContextMode
  contextFocus?: ContextFocus | null
  answerMode?: AnswerMode | string
  algorithmContext?: AlgorithmContext | null
  answerBoundary?: AnswerBoundary | null
  agentPlan?: AgentPlan | null
  chatFiles?: ChatFileContext | null
  fileContextUsed?: boolean
  usedFileIds?: string[]
  fileWarnings?: string[]
  soilSummary?: SoilSummaryContext | null
  safetyValidation?: AnswerSafetyValidation | null
  answerSafetyStatus?: string
  answerViolations?: string[]
  intentRoute?: string | null
  questionType?: string | null
  webEvidenceResults?: WebEvidenceResult[]
  webEvidenceUsed?: boolean
  webEvidenceCount?: number
  webEvidenceWarnings?: string[]
  sourceBoundary?: string | null
  ragDegraded?: boolean
  degradeReason?: string | null
}
