import { getPlatformField } from '@/api/fields'
import { getAgentWorkspaceContext } from '@/api/agentWorkspace'
import type { AgentWorkspaceContext } from '@/types/agentWorkspace'
import type { FieldDetail } from '@/types/fields'
import type { Farm, Field, GrowingSeason } from '@/types/imagery'
import { isSafeEntityId } from '@/router/access'

export interface FieldResolutionServices {
  getField: typeof getPlatformField
  getWorkspace: typeof getAgentWorkspaceContext
}

export interface AuthorizedFieldResolution {
  detail: FieldDetail
  farm: Farm
  field: Field
  selectedSeason: GrowingSeason | null
  workspace: AgentWorkspaceContext
}

const defaults: FieldResolutionServices = { getField: getPlatformField, getWorkspace: getAgentWorkspaceContext }

export async function resolveAuthorizedField(
  requestedFieldId: string,
  preferredSeasonId = '',
  signal?: AbortSignal,
  services: FieldResolutionServices = defaults,
): Promise<AuthorizedFieldResolution | null> {
  if (!isSafeEntityId(requestedFieldId)) return null
  const detail = await services.getField(requestedFieldId, signal)
  if (detail.id !== requestedFieldId) return null
  const workspace = await services.getWorkspace({ farm_id: detail.farm_id, field_id: detail.id }, signal)
  const field = workspace.fields.find(item => item.field_id === detail.id && item.farm_id === detail.farm_id)
  const farm = workspace.farms.find(item => item.farm_id === detail.farm_id)
  if (!field || !farm) return null
  const selectedSeason = preferredSeasonId
    ? workspace.seasons.find(item => item.season_id === preferredSeasonId && item.field_id === detail.id && item.farm_id === detail.farm_id) ?? null
    : null
  return { detail, farm, field, selectedSeason, workspace }
}

export const FIELD_TABS = ['overview', 'data', 'records', 'results'] as const
export type FieldTab = typeof FIELD_TABS[number]
export function normalizeFieldTab(value: unknown): FieldTab {
  return typeof value === 'string' && FIELD_TABS.includes(value as FieldTab) ? value as FieldTab : 'overview'
}
