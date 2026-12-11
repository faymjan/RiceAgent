import type { CultivationResultForUser, PhenologyResultForUser, ResultPresentation, ResultStructuredItemForUser, ResultTechnicalItem } from '@/domain/result'
import type { AlgorithmRegistryResultResponse, AlgorithmRegistryTask } from '@/types/algorithms'
import { isReadableAuthorizedResult } from '@/utils/resultReadability'
import { mapArtifactForUser } from './artifact'
import { mapEvidenceForUser, type RawEvidenceForMapping } from './evidence'
import { presentAssistantText } from './assistantText'
import { algorithmPresentation } from './algorithmPresentation'
import type { SpatialResultType } from '@/domain/spatial'

export interface ResultContextLabels {
  field?: string
  season?: string
  asset?: string
}

function record(value: unknown): Record<string, unknown> | null {
  return value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : null
}

function numeric(sources: Array<Record<string, unknown> | null | undefined>, keys: string[]): number | null {
  for (const source of sources) {
    for (const key of keys) {
      const value = source?.[key]
      if (typeof value === 'number' && Number.isFinite(value)) return value
    }
  }
  return null
}

function text(sources: Array<Record<string, unknown> | null | undefined>, keys: string[]): string {
  for (const source of sources) {
    for (const key of keys) {
      const value = source?.[key]
      if (typeof value === 'string' && value.trim()) return presentAssistantText(value.trim())
    }
  }
  return ''
}

function firstRecord(sources: Array<Record<string, unknown> | null | undefined>, keys: string[]) {
  for (const source of sources) {
    for (const key of keys) {
      const value = record(source?.[key])
      if (value) return value
    }
  }
  return null
}

function firstArray(sources: Array<Record<string, unknown> | null | undefined>, keys: string[]) {
  for (const source of sources) {
    for (const key of keys) {
      const value = source?.[key]
      if (Array.isArray(value)) return value
    }
  }
  return []
}

function structuredItems(values: unknown[], prefix: string): ResultStructuredItemForUser[] {
  return values.flatMap((value, index) => {
    if (typeof value === 'string' && value.trim()) return [{ id: `${prefix}-${index}`, label: presentAssistantText(value.trim()), detail: '' }]
    const item = record(value)
    if (!item) return []
    const label = text([item], ['title', 'name', 'stage', 'stage_name', 'phase', 'label'])
    const detail = text([item], ['detail', 'description', 'recommendation', 'action', 'content', 'summary'])
    const date = text([item], ['date', 'start_date', 'predicted_date'])
    if (!label && !detail) return []
    return [{ id: `${prefix}-${index}`, label: label || detail, detail: label ? detail : '', value: date || undefined }]
  })
}

function mapCultivationResult(sources: Array<Record<string, unknown> | null | undefined>): CultivationResultForUser {
  return {
    stages: structuredItems(firstArray(sources, ['stages', 'plan_stages', 'management_stages', 'schedule']), 'stage'),
    recommendations: structuredItems(firstArray(sources, ['recommendations', 'management_recommendations', 'key_actions']), 'recommendation'),
  }
}

const PHENOLOGY_DATE_LABELS: Record<string, string> = {
  sowing: '播种', sowing_date: '播种', emergence: '出苗', tillering: '分蘖', jointing: '拔节',
  transplanting: '移栽', booting: '孕穗', filling: '灌浆', heading: '抽穗', flowering: '开花', maturity: '成熟', harvest: '收获',
}

function mapPhenologyResult(sources: Array<Record<string, unknown> | null | undefined>): PhenologyResultForUser {
  const dates = firstRecord(sources, ['phenology_dates', 'stage_dates', 'predicted_dates'])
  const order = ['sowing','emergence','transplanting','tillering','jointing','booting','heading','flowering','filling','maturity']
  const timeline = dates ? Object.entries(dates).sort(([a],[b]) => (order.indexOf(a) < 0 ? 99 : order.indexOf(a)) - (order.indexOf(b) < 0 ? 99 : order.indexOf(b))).flatMap(([key, value], index) => {
    if (value === null) return [{ id: `phenology-${index}`, label: PHENOLOGY_DATE_LABELS[key.toLowerCase()] || key, detail: '', value: key === 'transplanting' ? '无移栽日期' : '未返回日期' }]
    if (typeof value !== 'string' || !value.trim()) return []
    return [{ id: `phenology-${index}`, label: PHENOLOGY_DATE_LABELS[key.toLowerCase()] || presentAssistantText(key), detail: '', value: presentAssistantText(value.trim()) }]
  }) : []
  return {
    currentStage: '',
    timeline,
    boundary: text(sources, ['uncertainty', 'boundary', 'applicability_boundary', 'limitations']),
  }
}

function formatRate(value: number) {
  return `${Number.isInteger(value) ? value.toFixed(0) : value.toFixed(2)} kg 商品肥/亩`
}

function evidenceCandidates(response: AlgorithmRegistryResultResponse): RawEvidenceForMapping[] {
  const result = response.result
  const sources = [result?.summary, result?.result_summary_json, result?.raw_metadata_json]
  const keys = ['evidence', 'knowledge_evidence', 'citations', 'references']
  const values: RawEvidenceForMapping[] = []
  for (const source of sources) {
    for (const key of keys) {
      const candidate = source?.[key]
      if (!Array.isArray(candidate)) continue
      for (const item of candidate) if (record(item)) values.push(item as RawEvidenceForMapping)
    }
  }
  return values
}

function sourceName(task: AlgorithmRegistryTask, labels: ResultContextLabels) {
  return labels.asset || (task.asset_id ? '已授权分析数据' : '任务登记数据')
}

function spatialResultType(value: unknown): SpatialResultType {
  const key = typeof value === 'string' ? value.toLowerCase() : ''
  if (key.includes('multispectral') || key.includes('m3m')) return 'multispectral'
  if (key.includes('satellite')) return 'satellite'
  if (key.includes('rgb')) return 'rgb'
  return 'none'
}

function recordTechnicalItems(label: string, value: Record<string, unknown> | null | undefined): ResultTechnicalItem[] {
  if (!value) return []
  return Object.entries(value).map(([key, detail]) => ({ label, value: `${key}: ${String(detail)}` }))
}

export function mapAuthorizedResultPresentation(
  task: AlgorithmRegistryTask,
  response: AlgorithmRegistryResultResponse,
  labels: ResultContextLabels = {},
): ResultPresentation | null {
  if (!isReadableAuthorizedResult(task.task_id, response) || !response.result) return null
  const result = response.result
  const algorithm = algorithmPresentation(result.algorithm_key || task.algorithm_key || result.algorithm_id || task.algorithm_id)
  const metadata = record(result.raw_metadata_json)
  const nestedStats = record(metadata?.stats) || record(record(metadata?.result)?.stats)
  const sources = [result.metrics, result.metrics_json, result.summary, result.result_summary_json, result.stats, nestedStats]
  const min = numeric(sources, ['min_rate_kg_per_mu', 'rate_min_kg_per_mu', 'actual_min_rate_kg_per_mu', 'min'])
  const mean = numeric(sources, ['mean_rate_kg_per_mu', 'average_rate_kg_per_mu', 'actual_mean_rate_kg_per_mu', 'mean'])
  const max = numeric(sources, ['max_rate_kg_per_mu', 'rate_max_kg_per_mu', 'actual_max_rate_kg_per_mu', 'max'])
  const metrics = []
  if (algorithm.kind === 'fertilizer') {
    if (mean !== null) metrics.push({ label: '平均施用量', value: formatRate(mean), emphasis: true })
    if (min !== null) metrics.push({ label: '最低施用量', value: formatRate(min) })
    if (max !== null) metrics.push({ label: '最高施用量', value: formatRate(max) })
    if (min !== null && max !== null) metrics.push({ label: '执行范围', value: `${Number.isInteger(min) ? min.toFixed(0) : min.toFixed(2)}–${Number.isInteger(max) ? max.toFixed(0) : max.toFixed(2)} kg 商品肥/亩` })
  }
  const summary = text(sources, ['headline', 'summary', 'plan_summary', 'stage_name', 'growth_stage', 'description'])
    || (algorithm.kind === 'fertilizer' ? '处方结果已通过授权结果登记，可查看真实指标与受控文件。' : '分析结果已完成登记，可查看可信摘要与受控文件。')
  const artifacts = response.result_files.map(mapArtifactForUser)
  const snapshot = record(result.input_snapshot) || record(task.input_snapshot)
  const authority = record(snapshot?.mapping_authority) || record(snapshot?.planting_authority)
    || record(record(snapshot?.inputs)?.planting_authority)
  const dataSources = [{ label: '使用的数据', detail: sourceName(task, labels) }]
  const weather = record(snapshot?.weather_authority) || record(record(snapshot?.inputs)?.weather_authority)
  if (weather) {
    dataSources.push({ label: '本次天气来源 / 版本', detail: `${text([weather], ['provider'])} · ${text([weather], ['source_ref'])} / ${text([weather], ['source_version'])}` })
    dataSources.push({ label: '天气确认 / 确认人', detail: `${text([weather], ['version'])} / ${text([weather], ['confirmed_by'])}` })
    dataSources.push({ label: '授权请求日期 / 单位 / 时区策略', detail: `${text([weather], ['requested_start'])} 至 ${text([weather], ['requested_end'])} · ${text([weather], ['unit_group'])} · ${text([weather], ['timezone'])}` })
    dataSources.push({ label: '天气来源边界', detail: '执行时保存的来源合同；实际天气覆盖以原生结果为准。' })
  }
  if (authority) {
    dataSources.push({ label: '本次执行的来源确认', detail: text([authority], ['source_ref', 'source']) })
    dataSources.push({ label: '来源版本 / 确认版本', detail: `${text([authority], ['source_version'])} / ${text([authority], ['version'])}` })
    dataSources.push({ label: '确认人 / 角色 / 时间', detail: `${text([authority], ['confirmed_by', 'confirmer'])} / ${text([authority], ['confirmer_role'])} / ${text([authority], ['confirmed_at'])}` })
    const roles = record(authority.roles)
    if (roles) dataSources.push({ label: '本次波段映射', detail: Object.entries(roles).filter(([, index]) => typeof index === 'number').map(([role, index]) => `${role} → ${index}`).join('；') })
    else if (authority.canonical_value) dataSources.push({ label: '本次栽培制度', detail: `${text([authority], ['business_value'])} → ${text([authority], ['canonical_value'])}` })
  }
  const cultivation = algorithm.kind === 'cultivation' ? mapCultivationResult(sources) : null
  const phenology = algorithm.kind === 'phenology' ? mapPhenologyResult(sources) : null
  const technicalItems: ResultTechnicalItem[] = [
    { label: 'Tool', value: String(result.algorithm_key || task.algorithm_key || task.algorithm_id) },
    { label: 'Task ID', value: task.task_id },
    { label: 'Result ID', value: result.id },
    { label: 'Result status', value: result.status },
    { label: 'Execution mode', value: String(result.execution_mode || task.execution_mode || 'UNKNOWN') },
    { label: 'Routing', value: `${task.source_system} / ${task.source_module}` },
    { label: 'Eligibility', value: String(task.integration_status || task.blocker_code || 'NOT_REPORTED') },
    ...(task.lifecycle_events || []).map(event => ({ label: 'Lifecycle', value: `${event.occurred_at} · ${event.status}${event.reason ? ` · ${event.reason}` : ''}` })),
    ...recordTechnicalItems('Provider', task.runtime_source_identity),
    ...recordTechnicalItems('Runtime', result.runtime_source_identity),
    ...artifacts.map(item => ({ label: 'Artifact', value: `${item.id} · ${item.fileType || 'UNKNOWN'} · ${item.technicalDetail.rawCode || 'UNCLASSIFIED'}` })),
  ]
  return {
    resultId: result.id,
    taskId: task.task_id,
    fieldId: task.field_id || null,
    kind: algorithm.kind,
    spatialType: spatialResultType(result.algorithm_key || task.algorithm_key || result.algorithm_id || task.algorithm_id),
    title: algorithm.result,
    sourceLabel: algorithm.source,
    status: 'complete',
    statusLabel: '已完成',
    executionStatusLabel: '执行已完成',
    readabilityStatusLabel: '成果可读取',
    fieldLabel: labels.field || (task.field_id ? '已授权田块' : '未关联田块'),
    seasonLabel: labels.season || (task.season_id ? '已授权生产季' : '未关联生产季'),
    summary,
    generatedAt: result.created_at || task.finished_at || task.created_at,
    metrics,
    dataSources,
    evidence: evidenceCandidates(response).map(mapEvidenceForUser),
    artifacts,
    previewArtifact: artifacts.find(item => item.group === 'preview' && item.downloadable) ?? null,
    machineArtifact: artifacts.find(item => item.group === 'recommended' && item.downloadable) ?? null,
    warnings: (result.warnings_json || result.warnings || []).map(presentAssistantText),
    cultivation,
    phenology,
    technicalItems,
  }
}
