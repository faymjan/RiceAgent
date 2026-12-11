import { get, put, post } from './client'
import type { AuthorityRecord } from './sourceAuthority'
export interface WeatherRecord extends AuthorityRecord {
  provider: string
  credential_ref: string
  coordinate_source: string
  latitude: number
  longitude: number
  timezone: string
  unit_group: string
  requested_start: string
  requested_end: string
  coverage_status: string
}
export interface WeatherAuthority {
  ready: boolean
  blocker_codes: string[]
  can_confirm: boolean
  credential_present: boolean
  credential_ref: string
  current: WeatherRecord | null
  expected_version: string | null
  history: WeatherRecord[]
  latitude: number | null
  longitude: number | null
  sowing_date: string | null
}
const path = (season: string, field: string) => `/api/agent/algorithm-tools/weather-authority/${encodeURIComponent(season)}/${encodeURIComponent(field)}`
export const readWeatherAuthority = (season: string, field: string) => get<WeatherAuthority>(path(season, field))
export const confirmWeatherAuthority = (season: string, field: string, body: Record<string, unknown>) => put<Record<string, unknown>, WeatherAuthority>(path(season, field), body)
export const revokeWeatherAuthority = (season: string, field: string, expected_version: string, reason: string) => post<Record<string, unknown>, WeatherAuthority>(`${path(season, field)}/revoke`, { expected_version, reason })
