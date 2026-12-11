export const FIELD_CONTEXT_STORAGE_KEY = 'rice_agent_field_context_v1'

export interface FieldContext {
  farm_id?: string
  farm_name?: string
  field_id?: string
  field_name?: string
  season_id?: string
  season_name?: string
  region: string
  variety_name: string
  cultivation_method: string
  growth_stage: string
  sowing_date: string
  target_yield_kg_per_mu: number
  latitude: number
  longitude: number
  seedling_status: string
  leaf_color: string
  tiller_count_per_mu: number
  pest_disease_status: string
}

export const DEFAULT_FIELD_CONTEXT: FieldContext = {
  farm_id: '',
  farm_name: '南京示范农场',
  field_id: '',
  field_name: '1号田',
  season_id: '',
  season_name: '2026 单季稻',
  region: '江苏省南京市',
  variety_name: '南粳9108',
  cultivation_method: '机插秧',
  growth_stage: '分蘖期',
  sowing_date: '2026-05-10',
  target_yield_kg_per_mu: 650,
  latitude: 32.06,
  longitude: 118.79,
  seedling_status: '苗情整齐',
  leaf_color: '叶色正常',
  tiller_count_per_mu: 180000,
  pest_disease_status: '无明显病虫害',
}

function toNumber(value: unknown, fallback: number): number {
  const parsed = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(parsed) ? parsed : fallback
}

export function cleanContextId(value: unknown): string | undefined {
  if (typeof value !== 'string') return undefined
  const trimmed = value.trim()
  if (!trimmed) return undefined
  const lower = trimmed.toLowerCase()
  if (lower.includes('_demo') || lower.startsWith('demo_')) return undefined
  return trimmed
}

export function defaultFieldContext(): FieldContext {
  return { ...DEFAULT_FIELD_CONTEXT }
}

export function normalizeFieldContext(value: Partial<FieldContext> | null | undefined): FieldContext {
  const base = defaultFieldContext()
  if (!value || typeof value !== 'object') return base

  return {
    farm_id: cleanContextId(value.farm_id) || base.farm_id,
    farm_name: value.farm_name || base.farm_name,
    field_id: cleanContextId(value.field_id) || base.field_id,
    field_name: value.field_name || base.field_name,
    season_id: cleanContextId(value.season_id) || base.season_id,
    season_name: value.season_name || base.season_name,
    region: value.region || base.region,
    variety_name: value.variety_name || base.variety_name,
    cultivation_method: value.cultivation_method || base.cultivation_method,
    growth_stage: value.growth_stage || base.growth_stage,
    sowing_date: value.sowing_date || base.sowing_date,
    target_yield_kg_per_mu: toNumber(value.target_yield_kg_per_mu, base.target_yield_kg_per_mu),
    latitude: toNumber(value.latitude, base.latitude),
    longitude: toNumber(value.longitude, base.longitude),
    seedling_status: value.seedling_status || base.seedling_status,
    leaf_color: value.leaf_color || base.leaf_color,
    tiller_count_per_mu: toNumber(value.tiller_count_per_mu, base.tiller_count_per_mu),
    pest_disease_status: value.pest_disease_status || base.pest_disease_status,
  }
}

export function loadFieldContext(): FieldContext {
  try {
    const raw = localStorage.getItem(FIELD_CONTEXT_STORAGE_KEY)
    if (!raw) return defaultFieldContext()
    return normalizeFieldContext(JSON.parse(raw) as Partial<FieldContext>)
  } catch {
    return defaultFieldContext()
  }
}

export function saveFieldContext(value: FieldContext): void {
  localStorage.setItem(FIELD_CONTEXT_STORAGE_KEY, JSON.stringify(normalizeFieldContext(value)))
}

export function resetFieldContext(): FieldContext {
  const next = defaultFieldContext()
  saveFieldContext(next)
  return next
}

export function formatFieldContextForPrompt(value: FieldContext): string {
  const ctx = normalizeFieldContext(value)
  return [
    '当前田块信息：',
    `农场：${ctx.farm_name || ctx.farm_id || '未指定'}`,
    `田块：${ctx.field_name || ctx.field_id || '未指定'}`,
    `生育季：${ctx.season_name || ctx.season_id || '未指定'}`,
    `地区：${ctx.region}`,
    `品种：${ctx.variety_name}`,
    `栽培方式：${ctx.cultivation_method}`,
    `生育期：${ctx.growth_stage}`,
    `播期：${ctx.sowing_date}`,
    `目标产量：${ctx.target_yield_kg_per_mu} kg/亩`,
    `苗情：${ctx.seedling_status}`,
    `叶色：${ctx.leaf_color}`,
    `茎蘖数：${ctx.tiller_count_per_mu}/亩`,
    `病虫害情况：${ctx.pest_disease_status}`,
  ].join('\n')
}
