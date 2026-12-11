import { get, put, post } from './client'

export interface AuthorityRecord {
  version: string
  source_ref: string
  source_version: string
  confirmed_by: string
  confirmer_role: string
  confirmed_at: string
  invalidated_at?: string | null
  invalidation_reason?: string | null
  canonical_value?: string
  roles?: Record<string, number>
}
export interface SourceAuthority {
  ready: boolean
  can_confirm: boolean
  expected_version: string | null
  current: AuthorityRecord | null
  business_value?: string | null
  business_choices: string[]
  asset_hash?: string
  history: AuthorityRecord[]
}
const path = (kind: string, id: string) => `/api/agent/algorithm-tools/authority/${kind}/${encodeURIComponent(id)}`
export const readSourceAuthority = (kind: string, id: string) => get<SourceAuthority>(path(kind, id))
export const confirmSourceAuthority = (kind: string, id: string, body: Record<string, unknown>) => put<Record<string, unknown>, SourceAuthority>(path(kind, id), body)
export const revokeSourceAuthority = (kind: string, id: string, expected_version: string, reason: string) => post<Record<string, unknown>, SourceAuthority>(`${path(kind, id)}/revoke`, { expected_version, reason })
