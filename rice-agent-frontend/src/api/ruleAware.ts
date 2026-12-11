import { API_BASE_URL, ApiRequestError, post } from './client'
import { mapChatFile } from './chatFiles'
import type {
  RuleAwareRequest,
  RuleAwareResponse,
  ApiMatchedRule,
  ApiEvidenceItem,
  ApiAnalysisSummary,
  AgentPlan,
  AnswerBoundary,
  ChatFileContext,
  WebEvidenceResult,
  ContextFocus,
  ContextMode,
  RuleAwareUiAnswerMode,
} from '@/types/api'
import type { AnswerResult, EvidenceItem, MatchedRule, AnalysisSummary } from '@/types/riceAgent'

// ── Public call ───────────────────────────────────────────────────────────────

export interface RuleAwareParams {
  query: string
  region?: string
  variety?: string
  season?: string
  top_k?: number
  answerMode?: RuleAwareUiAnswerMode
  contextMode?: ContextMode
  contextFocus?: ContextFocus
  farmId?: string
  fieldId?: string
  seasonId?: string
  assetId?: string
  algorithmTaskId?: string
  registryTaskId?: string
  trustedResultId?: string
  fileIds?: string[]
  webEvidenceResults?: WebEvidenceResult[]
  signal?: AbortSignal
}

export interface RuleAwareResult {
  answerResult: AnswerResult
  evidenceList: EvidenceItem[]
}

export interface RuleAwareStreamStep {
  type: 'step'
  id: string
  status: 'running' | 'done' | 'warning' | 'error'
  label: string
  detail?: string
}

export interface RuleAwareStreamMetadata {
  type: 'metadata'
  context_pack_used?: boolean
  context_scope?: string | null
  context_guardrails?: Record<string, unknown> | null
  context_unavailable_sections?: string[]
  answer_boundary?: AnswerBoundary | null
  agent_plan?: AgentPlan | null
  chat_files?: ChatFileContext | null
  answer_safety_status?: string
  answer_violations?: string[]
  question_type?: string | null
  web_evidence_results?: WebEvidenceResult[]
  web_evidence_used?: boolean
  web_evidence_count?: number
  web_evidence_warnings?: string[]
  source_boundary?: 'web_reference_only' | string | null
  rag_degraded?: boolean
  degrade_reason?: string | null
}

export interface RuleAwareStreamHandlers {
  onStep?: (step: RuleAwareStreamStep) => void
  onMetadata?: (metadata: RuleAwareStreamMetadata) => void
  onDelta?: (text: string) => void
  onHeartbeat?: (payload: { elapsed_ms?: number; message?: string }) => void
  onFinal?: (result: RuleAwareResult) => void
  onDone?: () => void
}

export class RuleAwareStreamError extends Error {
  constructor(
    public readonly detail: string,
    public readonly fallbackAllowed: boolean,
    public readonly status = 0,
  ) {
    super(detail)
    this.name = 'RuleAwareStreamError'
  }
}

function cleanRuleAwareId(value: string | undefined): string | undefined {
  if (typeof value !== 'string') return undefined
  const trimmed = value.trim()
  if (!trimmed) return undefined
  const lower = trimmed.toLowerCase()
  if (lower.includes('_demo') || lower.startsWith('demo_')) return undefined
  return trimmed
}

function cleanWorkspaceScopeId(value: string | undefined): string | undefined {
  if (typeof value !== 'string') return undefined
  const trimmed = value.trim()
  return trimmed || undefined
}

export async function callRuleAwareAnswer(params: RuleAwareParams): Promise<RuleAwareResult> {
  const body = buildRuleAwareBody(params)

  const raw = await post<RuleAwareRequest, RuleAwareResponse>(
    '/api/rule-aware-answer',
    body,
    params.signal,
  )

  return mapRuleAwareResponse(raw)
}

export async function streamRuleAwareAnswer(
  params: RuleAwareParams,
  handlers: RuleAwareStreamHandlers,
): Promise<RuleAwareResult> {
  const url = `${API_BASE_URL}/api/rule-aware-answer/stream`
  const body = buildRuleAwareBody(params)

  let response: Response
  try {
    response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: params.signal,
      credentials: 'include',
    })
  } catch (err) {
    if (err instanceof Error && err.name === 'AbortError') throw err
    throw new RuleAwareStreamError(err instanceof Error ? err.message : 'stream network error', true, 0)
  }

  if (!response.ok || !response.body) {
    let detail = `HTTP ${response.status}`
    try {
      const errBody = await response.json()
      if (typeof errBody.detail === 'string') detail = errBody.detail
    } catch {
      // ignore
    }
    throw new RuleAwareStreamError(detail, true, response.status)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let finalResult: RuleAwareResult | null = null

  const processBlock = (block: string) => {
    const dataLines = block
      .split(/\r?\n/)
      .filter((line) => line.startsWith('data:'))
      .map((line) => line.slice(5).trimStart())
    if (!dataLines.length) return
    const rawData = dataLines.join('\n')
    const payload = JSON.parse(rawData) as { type?: string; [key: string]: unknown }
    const type = payload.type

    if (type === 'step') {
      handlers.onStep?.(payload as unknown as RuleAwareStreamStep)
    } else if (type === 'metadata') {
      handlers.onMetadata?.(payload as unknown as RuleAwareStreamMetadata)
    } else if (type === 'delta') {
      handlers.onDelta?.(String(payload.text ?? ''))
    } else if (type === 'heartbeat') {
      handlers.onHeartbeat?.({
        elapsed_ms: typeof payload.elapsed_ms === 'number' ? payload.elapsed_ms : undefined,
        message: typeof payload.message === 'string' ? payload.message : undefined,
      })
    } else if (type === 'final') {
      finalResult = mapRuleAwareResponse(payload as unknown as RuleAwareResponse)
      handlers.onFinal?.(finalResult)
    } else if (type === 'done') {
      handlers.onDone?.()
    } else if (type === 'error') {
      throw new RuleAwareStreamError(
        typeof payload.message === 'string' ? payload.message : 'stream error',
        false,
        typeof payload.status_code === 'number' ? payload.status_code : 500,
      )
    }
  }

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const blocks = buffer.split(/\r?\n\r?\n/)
    buffer = blocks.pop() ?? ''
    for (const block of blocks) {
      if (block.trim()) processBlock(block)
    }
  }
  buffer += decoder.decode()
  if (buffer.trim()) processBlock(buffer)

  if (!finalResult) {
    throw new RuleAwareStreamError('stream ended without final answer', true, 0)
  }
  return finalResult
}

function buildRuleAwareBody(params: RuleAwareParams): RuleAwareRequest {
  const taskId = cleanRuleAwareId(params.registryTaskId || params.algorithmTaskId)
  const trustedResultId = cleanRuleAwareId(params.trustedResultId)
  const hasAlgorithmResultContext = Boolean(taskId || trustedResultId)
  const contextMode = hasAlgorithmResultContext ? 'farm' : params.contextMode
  const contextFocus = hasAlgorithmResultContext ? 'algorithm_task' : params.contextFocus
  return {
    question: params.query,
    region: params.region || undefined,
    variety_id: params.variety || undefined,
    season: params.season || undefined,
    top_k: params.top_k ?? 8,
    answer_mode: params.answerMode,
    mode: params.answerMode,
    context_mode: contextMode,
    context_focus: contextFocus,
    farm_id: contextMode === 'farm' ? cleanWorkspaceScopeId(params.farmId) : undefined,
    field_id: contextMode === 'farm' ? cleanWorkspaceScopeId(params.fieldId) : undefined,
    season_id: contextMode === 'farm' ? cleanWorkspaceScopeId(params.seasonId) : undefined,
    asset_id: contextMode === 'farm' ? cleanWorkspaceScopeId(params.assetId) : undefined,
    algorithm_task_id: taskId,
    registry_task_id: taskId,
    trusted_result_id: trustedResultId,
    file_ids: params.fileIds?.filter((fileId) => fileId.trim()),
    web_evidence_results: params.webEvidenceResults?.slice(0, 5),
  }
}

function mapRuleAwareResponse(raw: RuleAwareResponse): RuleAwareResult {
  return {
    answerResult: mapToAnswerResult(raw),
    evidenceList: mapEvidence(raw.evidence),
  }
}

// ── Mappers ───────────────────────────────────────────────────────────────────

export function mapToAnswerResult(raw: RuleAwareResponse): AnswerResult {
  const suggestions =
    raw.suggestions?.length
      ? raw.suggestions
      : raw.rule_check?.suggestions ?? []

  return {
    answer: raw.answer,
    suggestions,
    warnings: raw.warnings ?? [],
    risk_tags: raw.risk_tags ?? [],
    matched_rules: (raw.matched_rules ?? []).map(mapRule),
    blocked_actions: raw.blocked_actions ?? [],
    compliant: raw.rule_check?.compliant ?? true,
    model: raw.model,
    topic_summary: '',
    llmStatus: raw.llm_status,
    truncated: raw.truncated ?? false,
    llmFinishReason: raw.llm_finish_reason ?? null,
    answerScope: raw.answer_scope,
    regionStatus: raw.region_status,
    confidenceLevel: raw.confidence_level,
    missingFields: raw.missing_fields ?? [],
    canGeneratePrescription: raw.can_generate_prescription,
    contextMode: raw.context_mode,
    contextFocus: raw.context_focus ?? null,
    answerMode: raw.answer_mode,
    algorithmContext: raw.algorithm_context ?? null,
    answerBoundary: raw.answer_boundary ?? null,
    agentPlan: raw.agent_plan ?? null,
    chatFiles: raw.chat_files
      ? {
          ...raw.chat_files,
          files: (raw.chat_files.files ?? []).map((file) => mapChatFile(file)),
          warnings: raw.chat_files.warnings ?? [],
          missing_file_ids: raw.chat_files.missing_file_ids ?? [],
          source_boundary: 'session_upload_only',
          can_be_used_for_formal_prescription: false,
        }
      : null,
    fileContextUsed: Boolean(raw.file_context_used || raw.chat_files?.files?.length),
    usedFileIds: raw.used_file_ids ?? raw.chat_files?.files?.map((file) => file.file_id) ?? [],
    fileWarnings: raw.file_warnings ?? raw.chat_files?.warnings ?? [],
    soilSummary: raw.soil_summary ?? null,
    safetyValidation: raw.safety_validation ?? null,
    answerSafetyStatus: raw.answer_safety_status,
    answerViolations: raw.answer_violations ?? [],
    intentRoute: raw.intent_route ?? null,
    questionType: raw.question_type ?? null,
    webEvidenceResults: raw.web_evidence_results ?? [],
    webEvidenceUsed: raw.web_evidence_used ?? false,
    webEvidenceCount: raw.web_evidence_count ?? raw.web_evidence_results?.length ?? 0,
    webEvidenceWarnings: raw.web_evidence_warnings ?? [],
    sourceBoundary: raw.source_boundary ?? null,
    ragDegraded: raw.rag_degraded ?? false,
    degradeReason: raw.degrade_reason ?? null,
    analysisSummary: raw.analysis_summary ? mapAnalysisSummary(raw.analysis_summary) : undefined,
  }
}

function mapRule(r: ApiMatchedRule): MatchedRule {
  const levelMap: Record<string, MatchedRule['level']> = {
    info: 'info',
    warning: 'warning',
    high: 'block',
  }
  return {
    id: r.rule_id,
    name: r.category,
    desc: r.description,
    level: levelMap[r.risk_level] ?? 'info',
  }
}

function mapEvidence(items: ApiEvidenceItem[]): EvidenceItem[] {
  return items.map((item) => ({
    source_title: item.source_title ?? '未知来源',
    topic_name: item.topic_name ?? '',
    section_path: item.section_path ?? '',
    score: typeof item.score === 'number' ? item.score : 0,
    content: item.content ?? '',
    page_start: typeof item.page_start === 'number' ? item.page_start : null,
    page_end: typeof item.page_end === 'number' ? item.page_end : null,
    citation_capability: typeof item.citation_capability === 'string' ? item.citation_capability : null,
  }))
}

function mapAnalysisSummary(raw: ApiAnalysisSummary): AnalysisSummary {
  return {
    intent: raw.intent,
    risk_assessment: raw.risk_assessment,
    evidence_summary: raw.evidence_summary,
    answer_strategy: raw.answer_strategy,
  }
}
