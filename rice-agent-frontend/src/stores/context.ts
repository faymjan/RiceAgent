import { computed, ref, watch } from 'vue'
import { defineStore } from 'pinia'
import type { UserOrganizationScope } from '@/domain/auth'
import type { ContextSelection, RequestedContextIntent } from '@/domain/context'
import type { AgentWorkspaceContext } from '@/types/agentWorkspace'
import { defaultFieldContext, normalizeFieldContext, type FieldContext } from '@/types/fieldContext'
import type { Farm, Field, GrowingSeason } from '@/types/imagery'
import type { ConversationStorageLike } from '@/types/chat'

const EMPTY_SELECTION = (): ContextSelection => ({ farmId: '', fieldId: '', seasonId: '' })

function sameScope(a: UserOrganizationScope | null, b: UserOrganizationScope | null) {
  return Boolean(a && b && a.userId === b.userId && a.orgId === b.orgId)
}

function contextStorageKey(scope: UserOrganizationScope) {
  return `rice_agent_field_context_v2:${encodeURIComponent(scope.userId)}:${encodeURIComponent(scope.orgId)}`
}

function browserStorage(): ConversationStorageLike | null {
  return typeof window === 'undefined' ? null : window.localStorage
}

export const useContextStore = defineStore('context', () => {
  const ownerScope = ref<UserOrganizationScope | null>(null)
  const selection = ref<ContextSelection>(EMPTY_SELECTION())
  const requestedIntent = ref<RequestedContextIntent | null>(null)
  const authorizedFarms = ref<Farm[]>([])
  const authorizedFields = ref<Field[]>([])
  const authorizedSeasons = ref<GrowingSeason[]>([])
  const currentFarm = ref<Farm | null>(null)
  const currentField = ref<Field | null>(null)
  const currentSeason = ref<GrowingSeason | null>(null)
  const fieldContext = ref<FieldContext>(defaultFieldContext())
  const hydrationStatus = ref<'idle' | 'loading' | 'ready' | 'failed'>('idle')
  const error = ref('')
  const requestEpoch = ref(0)
  let storage: ConversationStorageLike | null = null
  let hydratingStorage = false

  const apiSelection = computed(() => ({
    farm_id: selection.value.farmId || undefined,
    field_id: selection.value.fieldId || undefined,
    season_id: selection.value.seasonId || undefined,
  }))

  function resetWorkingState() {
    requestEpoch.value += 1
    selection.value = EMPTY_SELECTION()
    requestedIntent.value = null
    authorizedFarms.value = []
    authorizedFields.value = []
    authorizedSeasons.value = []
    currentFarm.value = null
    currentField.value = null
    currentSeason.value = null
    fieldContext.value = defaultFieldContext()
    hydrationStatus.value = 'idle'
    error.value = ''
  }

  function setOwnerScope(next: UserOrganizationScope, storageOverride?: ConversationStorageLike) {
    if (sameScope(ownerScope.value, next)) return
    hydratingStorage = true
    try {
      resetWorkingState()
      ownerScope.value = { ...next }
      storage = storageOverride ?? browserStorage()
      const raw = storage?.getItem(contextStorageKey(next))
      if (raw) fieldContext.value = normalizeFieldContext(JSON.parse(raw) as Partial<FieldContext>)
    } catch {
      fieldContext.value = defaultFieldContext()
    } finally {
      hydratingStorage = false
    }
  }

  function setRequestedFieldIntent(fieldId: string) {
    requestedIntent.value = { kind: 'field-route', fieldId }
  }

  function clearRequestedIntent() {
    requestedIntent.value = null
  }

  function beginHydration() {
    requestEpoch.value += 1
    hydrationStatus.value = 'loading'
    error.value = ''
    return requestEpoch.value
  }

  function applyAuthorizedWorkspace(token: number, response: AgentWorkspaceContext, requested: ContextSelection): boolean {
    if (token !== requestEpoch.value || !ownerScope.value) return false
    authorizedFarms.value = response.farms
    authorizedFields.value = response.fields
    authorizedSeasons.value = response.seasons

    const farm = requested.farmId ? response.farms.find((item) => item.farm_id === requested.farmId) ?? null : null
    const field = requested.fieldId
      ? response.fields.find((item) => item.field_id === requested.fieldId && (!requested.farmId || item.farm_id === requested.farmId)) ?? null
      : null
    const season = requested.seasonId
      ? response.seasons.find((item) => item.season_id === requested.seasonId && (!requested.fieldId || item.field_id === requested.fieldId)) ?? null
      : null

    selection.value = {
      farmId: farm?.farm_id ?? '',
      fieldId: field?.field_id ?? '',
      seasonId: season?.season_id ?? '',
    }
    currentFarm.value = farm
    currentField.value = field
    currentSeason.value = season
    fieldContext.value = normalizeFieldContext({
      ...fieldContext.value,
      farm_id: farm?.farm_id ?? '',
      farm_name: farm?.farm_name ?? fieldContext.value.farm_name,
      field_id: field?.field_id ?? '',
      field_name: field?.field_name ?? fieldContext.value.field_name,
      season_id: season?.season_id ?? '',
      season_name: season?.season_name ?? fieldContext.value.season_name,
      variety_name: season?.variety_name ?? fieldContext.value.variety_name,
      sowing_date: season?.sowing_date ?? fieldContext.value.sowing_date,
      target_yield_kg_per_mu: season?.target_yield_kg_per_mu ?? fieldContext.value.target_yield_kg_per_mu,
    })
    hydrationStatus.value = 'ready'
    return true
  }

  function failHydration(token: number, message: string) {
    if (token !== requestEpoch.value) return false
    hydrationStatus.value = 'failed'
    error.value = message
    return true
  }

  function selectFarm(farmId: string): boolean {
    const farm = authorizedFarms.value.find((item) => item.farm_id === farmId)
    if (!farm && farmId) return false
    selection.value = { farmId: farm?.farm_id ?? '', fieldId: '', seasonId: '' }
    currentFarm.value = farm ?? null
    currentField.value = null
    currentSeason.value = null
    fieldContext.value = normalizeFieldContext({ ...fieldContext.value, farm_id: farm?.farm_id ?? '', farm_name: farm?.farm_name, field_id: '', season_id: '' })
    return true
  }

  function selectField(fieldId: string): boolean {
    const field = authorizedFields.value.find((item) => item.field_id === fieldId && (!selection.value.farmId || item.farm_id === selection.value.farmId))
    if (!field && fieldId) return false
    selection.value = { ...selection.value, fieldId: field?.field_id ?? '', seasonId: '' }
    currentField.value = field ?? null
    currentSeason.value = null
    fieldContext.value = normalizeFieldContext({ ...fieldContext.value, field_id: field?.field_id ?? '', field_name: field?.field_name, season_id: '' })
    return true
  }

  function selectSeason(seasonId: string): boolean {
    const season = authorizedSeasons.value.find((item) => item.season_id === seasonId && (!selection.value.fieldId || item.field_id === selection.value.fieldId))
    if (!season && seasonId) return false
    selection.value = { ...selection.value, seasonId: season?.season_id ?? '' }
    currentSeason.value = season ?? null
    fieldContext.value = normalizeFieldContext({
      ...fieldContext.value,
      season_id: season?.season_id ?? '',
      season_name: season?.season_name ?? fieldContext.value.season_name,
      variety_name: season?.variety_name ?? fieldContext.value.variety_name,
      sowing_date: season?.sowing_date ?? fieldContext.value.sowing_date,
      target_yield_kg_per_mu: season?.target_yield_kg_per_mu ?? fieldContext.value.target_yield_kg_per_mu,
    })
    return true
  }

  function replaceFieldContext(next: FieldContext) {
    fieldContext.value = normalizeFieldContext(next)
  }

  function clearScopedState() {
    hydratingStorage = true
    try {
      resetWorkingState()
      ownerScope.value = null
      storage = null
    } finally {
      hydratingStorage = false
    }
  }

  watch(fieldContext, (value) => {
    if (hydratingStorage || !storage || !ownerScope.value) return
    try {
      storage.setItem(contextStorageKey(ownerScope.value), JSON.stringify(normalizeFieldContext(value)))
    } catch {
      // Scoped context persistence is a convenience; failures do not change authorization.
    }
  }, { deep: true, flush: 'sync' })

  return {
    ownerScope, selection, requestedIntent, authorizedFarms, authorizedFields, authorizedSeasons,
    currentFarm, currentField, currentSeason, fieldContext, hydrationStatus, error, requestEpoch, apiSelection,
    setOwnerScope, setRequestedFieldIntent, clearRequestedIntent, beginHydration, applyAuthorizedWorkspace, failHydration,
    selectFarm, selectField, selectSeason, replaceFieldContext, clearScopedState,
  }
})
