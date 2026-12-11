import { mapAssetStatus } from './asset'
import type { FarmGroupPresentation, FieldAssetPresentation, FieldSoilPresentation, ProductionRecordPresentation } from '@/domain/farm'
import type { AgentWorkspaceContext, WorkspaceAsset } from '@/types/agentWorkspace'
import type { FieldDetail } from '@/types/fields'
import type { FertilizerRecord } from '@/types/fertilizerRecord'
import type { FarmOperationRecord } from '@/types/farmOperation'
import type { ImageryAssetPublic } from '@/types/imagery'
import type { SoilMetricSummary, SoilSamplePoint, SoilSummaryResponse } from '@/types/soil'

export function formatFieldArea(areaMu: number | null | undefined) {
  if (typeof areaMu !== 'number' || !Number.isFinite(areaMu)) return '面积未登记'
  return `${Number.isInteger(areaMu) ? areaMu.toFixed(0) : areaMu.toFixed(2)} 亩`
}

function seasonDisplay(fieldId: string, context: AgentWorkspaceContext, selectedSeasonId = '') {
  const seasons = context.seasons.filter(item => item.field_id === fieldId)
  const selected = selectedSeasonId ? seasons.find(item => item.season_id === selectedSeasonId) : undefined
  return { label: selected?.season_name || (selected ? `${selected.year} ${selected.crop}` : seasons.length ? `${seasons.length} 个生产季` : '暂无生产季'), count: seasons.length }
}

export function groupAuthorizedFarms(context: AgentWorkspaceContext, selectedSeasonId = ''): FarmGroupPresentation[] {
  return context.farms.map(farm => ({
    farmId: farm.farm_id,
    name: farm.farm_name,
    fields: context.fields.filter(field => field.farm_id === farm.farm_id).map(field => {
      const season = seasonDisplay(field.field_id, context, selectedSeasonId)
      return { fieldId: field.field_id, farmId: field.farm_id, name: field.field_name, areaLabel: formatFieldArea(field.area_mu), seasonLabel: season.label, seasonCount: season.count }
    }),
  })).filter(group => group.fields.length > 0)
}

export function fieldSeasonDisplay(fieldId: string, context: AgentWorkspaceContext, selectedSeasonId = '') {
  return seasonDisplay(fieldId, context, selectedSeasonId)
}

function imageryType(value: string) {
  const normalized = value.trim().toLowerCase().replace(/-/g, '_')
  if (normalized === 'rgb' || normalized === 'rgb_uav') return 'RGB 正射影像'
  if (normalized.includes('m3m') || normalized.includes('multispectral') || normalized === 'uav') return 'M3M 多光谱影像'
  if (normalized.includes('satellite')) return '卫星遥感影像'
  return value ? `${value} 影像` : '遥感影像'
}

export function mapFieldAssetForUser(raw: ImageryAssetPublic, scoped?: WorkspaceAsset): FieldAssetPresentation {
  const mapped = mapAssetStatus(scoped ? {
    asset_id: scoped.asset_id, asset_name: scoped.asset_name, status: scoped.status,
    eligibility: scoped.eligibility, eligibility_reason: scoped.eligibility_reason,
  } : raw)
  const diagnostic = `${mapped.technicalDetail.rawCode || ''} ${mapped.technicalDetail.rawReason || ''}`
  const bandUnresolved = /BAND_MAPPING_UNRESOLVED|波段映射/i.test(diagnostic)
  const statusLabel = bandUnresolved
    ? '需要确认波段信息'
    : /SERVICE_UNAVAILABLE/i.test(diagnostic)
      ? '相关分析服务暂不可用'
      : /NOT_ELIGIBLE/i.test(diagnostic)
        ? '当前不能用于此分析'
        : mapped.status === 'ready' ? '可用于分析' : mapped.status === 'unavailable' ? '暂不可用' : '需要处理'
  return {
    assetId: raw.asset_id,
    name: raw.asset_name || imageryType(raw.sensor_type),
    typeLabel: imageryType(raw.sensor_type),
    category: 'imagery',
    captureDate: raw.capture_date || '',
    modality: imageryType(raw.sensor_type),
    farmId: raw.farm_id,
    fieldId: raw.field_id,
    seasonId: raw.season_id,
    farmName: '',
    fieldName: '',
    seasonName: '',
    scopeLabel: '当前田块',
    scopeVerified: true,
    status: mapped.status,
    statusLabel,
    blocker: bandUnresolved ? '波段对应关系尚未确认，当前不能用于多光谱处方分析。' : '',
    technical: { crs: raw.crs || undefined, qualityStatus: raw.quality_status, analysisStatus: raw.analysis_status, fileType: raw.file_type },
  }
}

const SOIL_LABELS: Record<string, string> = {
  ph: 'pH', organic_matter_g_kg: '有机质', alkali_hydrolyzable_n_mg_kg: '碱解氮',
  available_p_mg_kg: '有效磷', available_k_mg_kg: '速效钾',
}

function soilMetric(key: string, metric: SoilMetricSummary) {
  const mean = metric.mean
  return { label: SOIL_LABELS[key] || key, value: typeof mean === 'number' && Number.isFinite(mean) ? mean.toFixed(2).replace(/\.?0+$/, '') : '—', unit: metric.unit || '' }
}

export function mapFieldSoilForUser(field: FieldDetail, points: SoilSamplePoint[]): FieldSoilPresentation {
  const summary: SoilSummaryResponse = field.soil_summary
  const fieldSpecific = summary.field_id === field.id
  const dates = points.map(item => item.sampled_at || '').filter(Boolean).sort().reverse()
  return {
    scopeLabel: fieldSpecific ? '当前田块土壤数据' : summary.sample_count ? '当前农场土壤摘要（尚未确认到当前田块）' : '当前田块土壤数据',
    sampleCount: summary.sample_count,
    metrics: Object.entries(summary.metrics_summary).filter(([key]) => Boolean(SOIL_LABELS[key])).map(([key, metric]) => soilMetric(key, metric)),
    latestSampleDate: dates[0] || '',
  }
}

const FERTILIZER_STAGES: Record<string, string> = {
  base_fertilizer: '基肥', tillering_fertilizer: '分蘖肥', panicle_fertilizer: '穗肥', grain_filling_fertilizer: '灌浆肥',
  topdressing: '追肥', foliar_fertilizer: '叶面肥', organic_fertilizer: '有机肥', compound_fertilizer: '复合肥',
  potassium_fertilizer: '钾肥', phosphorus_fertilizer: '磷肥', nitrogen_fertilizer: '氮肥', other: '其他施肥',
}

const OPERATION_TYPE_LABELS: Record<string, string> = {
  irrigation: '灌溉',
  field_scouting: '田间巡查',
  sowing: '播种',
  transplanting: '移栽',
  direct_seeding: '直播',
  drainage: '排水',
  field_drying: '晒田',
  weeding: '除草',
  pest_control: '病虫害防治',
  fertilizer_reference: '施肥事件引用',
  phenology_observation: '生育期观察',
  abnormal_event: '异常事件',
  preharvest_management: '收获前管理',
  harvest: '收获',
  other: '其他农事操作',
}

/** Converts API operation values to stable, user-facing product copy. */
export function operationTypeDisplay(value: string | null | undefined) {
  const normalized = value?.trim().toLowerCase().replace(/-/g, '_') || ''
  if (OPERATION_TYPE_LABELS[normalized]) return OPERATION_TYPE_LABELS[normalized]
  // Existing APIs may already provide a human-readable Chinese label. Unknown
  // provider values deliberately fail closed to neutral product copy.
  return value && /[\u3400-\u9fff]/.test(value) ? value : '已登记农事操作'
}

export function mapProductionRecordsForUser(operations: FarmOperationRecord[], fertilizers: FertilizerRecord[]): ProductionRecordPresentation[] {
  const operationItems = operations.map(record => ({
    recordKey: `operation:${record.operation_id}`, kind: 'operation' as const, kindLabel: '农事记录', title: record.title || operationTypeDisplay(record.operation_type),
    date: record.operation_date, detail: operationTypeDisplay(record.operation_type), unitText: record.area_affected_mu == null ? '' : `${record.area_affected_mu} 亩`,
  }))
  const fertilizerItems = fertilizers.map(record => ({
    recordKey: `fertilizer:${record.fertilizer_record_id}`, kind: 'fertilizer' as const, kindLabel: '施肥记录',
    title: record.title || FERTILIZER_STAGES[record.fertilizer_stage] || record.fertilizer_name,
    date: record.application_date, detail: record.fertilizer_name,
    unitText: record.amount_value == null ? '' : `${record.amount_value}${record.amount_unit ? ` ${record.amount_unit}` : ''}`,
  }))
  return [...operationItems, ...fertilizerItems].sort((a, b) => b.date.localeCompare(a.date))
}
