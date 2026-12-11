import type { BackendAuthContext } from '@/api/auth'
import type { RouteMeta } from 'vue-router'

const SAFE_ENTITY_ID = /^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$/
const CONTROL_OR_SLASH = /[\u0000-\u001F\u007F\\]/

export interface RouteAccessDecision {
  allowed: boolean
  reason: 'allowed' | 'authentication-required' | 'capability-required'
}

export function isSafeEntityId(value: unknown): value is string {
  return typeof value === 'string' && SAFE_ENTITY_ID.test(value)
}

export function sanitizeInternalRedirect(value: unknown): string | null {
  if (typeof value !== 'string' || !value.startsWith('/') || value.startsWith('//') || value.length > 2048) return null
  let decoded: string
  try {
    decoded = decodeURIComponent(value)
  } catch {
    return null
  }
  if (CONTROL_OR_SLASH.test(decoded) || decoded.startsWith('//')) return null
  try {
    const base = new URL('https://rice-agent.invalid')
    const candidate = new URL(value, base)
    if (candidate.origin !== base.origin || candidate.pathname === '/auth/login') return null
    return `${candidate.pathname}${candidate.search}${candidate.hash}`
  } catch {
    return null
  }
}

export function evaluateRouteAccess(
  meta: Pick<RouteMeta, 'requiresAuth' | 'requiredCapability'>,
  context: BackendAuthContext | null,
): RouteAccessDecision {
  if (meta.requiresAuth && !context) return { allowed: false, reason: 'authentication-required' }
  if (meta.requiredCapability && !context?.ui_capabilities[meta.requiredCapability]) {
    return { allowed: false, reason: 'capability-required' }
  }
  return { allowed: true, reason: 'allowed' }
}
