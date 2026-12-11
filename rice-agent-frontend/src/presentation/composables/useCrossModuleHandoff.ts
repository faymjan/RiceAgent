import type { LocationQuery, RouteLocationNormalizedLoaded, RouteLocationRaw } from 'vue-router'
import { isSafeEntityId } from '@/router/access'
import { ROUTE_NAMES } from '@/router/routeNames'

export type HandoffOrigin = 'assistant' | 'field' | 'tool' | 'result' | 'evidence' | 'direct'

const ORIGINS: readonly HandoffOrigin[] = ['assistant', 'field', 'tool', 'result', 'evidence', 'direct']

function queryString(query: LocationQuery, key: string) {
  const value = query[key]
  return typeof value === 'string' ? value : ''
}

export function handoffOrigin(query: LocationQuery): HandoffOrigin {
  const value = queryString(query, 'origin')
  return ORIGINS.includes(value as HandoffOrigin) ? value as HandoffOrigin : 'direct'
}

export function handoffId(query: LocationQuery, key: string) {
  const value = queryString(query, key)
  return isSafeEntityId(value) ? value : ''
}

export function handoffFieldTab(query: LocationQuery) {
  const value = queryString(query, 'returnTab')
  return ['overview', 'data', 'records', 'results'].includes(value) ? value : ''
}

export function handoffToolKey(query: LocationQuery) {
  const value = queryString(query, 'returnTool')
  return ['cultivation', 'phenology', 'rgb', 'multispectral', 'satellite'].includes(value) ? value : ''
}

export function handoffReturnLabel(query: LocationQuery, fallback = '返回上一页') {
  const origin = handoffOrigin(query)
  if (origin === 'assistant') return '返回智能助手'
  if (origin === 'field') return handoffFieldTab(query) === 'data' ? '返回田块数据' : handoffFieldTab(query) === 'results' ? '返回田块成果' : '返回田块'
  if (origin === 'tool') return '返回专业工具'
  if (origin === 'result') return '返回成果'
  if (origin === 'evidence') return '返回上一层'
  return fallback
}

export function handoffReturnTarget(route: RouteLocationNormalizedLoaded): RouteLocationRaw | null {
  const query = route.query
  const origin = handoffOrigin(query)
  if (origin === 'assistant') {
    const conversationId = handoffId(query, 'conversation')
    return conversationId ? { name: ROUTE_NAMES.assistantConversation, params: { conversationId } } : { name: ROUTE_NAMES.assistant }
  }
  if (origin === 'field') {
    const fieldId = handoffId(query, 'returnField')
    if (!fieldId) return null
    const tab = handoffFieldTab(query)
    const season = handoffId(query, 'season')
    return { name: ROUTE_NAMES.fieldDetail, params: { fieldId }, query: { ...(tab && tab !== 'overview' ? { tab } : {}), ...(season ? { season } : {}) } }
  }
  if (origin === 'result') {
    const resultId = handoffId(query, 'returnResult')
    return resultId ? { name: ROUTE_NAMES.resultDetail, params: { resultId }, query: { ...(queryString(query, 'returnResultTab') ? { tab: queryString(query, 'returnResultTab') } : {}) } } : { name: ROUTE_NAMES.results }
  }
  if (origin === 'tool') {
    const tool = handoffToolKey(query)
    const names = {
      cultivation: ROUTE_NAMES.expertCultivation,
      phenology: ROUTE_NAMES.expertPhenology,
      rgb: ROUTE_NAMES.expertRgb,
      multispectral: ROUTE_NAMES.expertMultispectral,
      satellite: ROUTE_NAMES.expertSatellite,
    } as const
    if (!tool) return { name: ROUTE_NAMES.expert }
    const forwarded = ['farm', 'field', 'season', 'asset', 'dose', 'min', 'max'].reduce<Record<string, string>>((next, key) => {
      const value = queryString(query, key)
      if (value) next[key] = value
      return next
    }, {})
    return { name: names[tool as keyof typeof names], query: { origin: 'tool-return', ...forwarded } }
  }
  return null
}

export function fieldHandoffQuery(fieldId: string, seasonId: string, tab: 'overview' | 'data' | 'records' | 'results', extra: Record<string, string> = {}) {
  return { origin: 'field', returnField: fieldId, ...(seasonId ? { season: seasonId } : {}), ...(tab !== 'overview' ? { returnTab: tab } : {}), ...extra }
}

export function assistantHandoffQuery(conversationId: string | null | undefined) {
  return { origin: 'assistant', ...(conversationId && isSafeEntityId(conversationId) ? { conversation: conversationId } : {}) }
}

export function resultHandoffQuery(resultId: string, tab = 'overview') {
  return { origin: 'result', returnResult: resultId, ...(tab !== 'overview' ? { returnResultTab: tab } : {}) }
}

export function toolHandoffQuery(tool: string, context: { farmId?: string; fieldId?: string; seasonId?: string; assetId?: string; dose?: string; minimum?: number | null; maximum?: number | null } = {}) {
  return {
    origin: 'tool', returnTool: tool,
    ...(context.farmId ? { farm: context.farmId } : {}),
    ...(context.fieldId ? { field: context.fieldId } : {}),
    ...(context.seasonId ? { season: context.seasonId } : {}),
    ...(context.assetId ? { asset: context.assetId } : {}),
    ...(context.dose ? { dose: context.dose } : {}),
    ...(context.minimum != null ? { min: String(context.minimum) } : {}),
    ...(context.maximum != null ? { max: String(context.maximum) } : {}),
  }
}
