import type { AllowedConsoleArea } from './user'

export type ConsoleScopeKind = 'authorized' | 'all_platform' | 'org' | 'farm' | 'field' | 'season'

export interface ConsoleScopeState {
  kind: ConsoleScopeKind
  org: string
  farm: string
  field: string
  season: string
}

export interface ConsoleScopeFilters {
  farm_id?: string
  field_id?: string
  season_id?: string
}

export function defaultScopeForArea(area: AllowedConsoleArea): ConsoleScopeState {
  if (area === 'platform_console') {
    return { kind: 'all_platform', org: '', farm: '', field: '', season: '' }
  }
  return { kind: 'authorized', org: '', farm: '', field: '', season: '' }
}

export function scopeFiltersForRecords(scope: ConsoleScopeState): ConsoleScopeFilters {
  if (scope.kind === 'farm') return { farm_id: scope.farm.trim() || undefined }
  if (scope.kind === 'field') {
    return {
      farm_id: scope.farm.trim() || undefined,
      field_id: scope.field.trim() || undefined,
    }
  }
  if (scope.kind === 'season') {
    return {
      farm_id: scope.farm.trim() || undefined,
      field_id: scope.field.trim() || undefined,
      season_id: scope.season.trim() || undefined,
    }
  }
  return {}
}

