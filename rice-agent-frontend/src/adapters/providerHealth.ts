import type { TechnicalDetail, UserSemanticStatus } from '@/domain/status'

export interface ProviderHealthForUser {
  status: UserSemanticStatus
  available: boolean
  message: string
  technicalDetail: TechnicalDetail
}

export function mapProviderHealth(raw: { online?: unknown; status?: unknown; message?: unknown; latency_ms?: unknown; raw?: unknown }): ProviderHealthForUser {
  const status = typeof raw.status === 'string' ? raw.status.trim().toUpperCase() : ''
  const available = raw.online === true || ['OK', 'HEALTHY', 'AVAILABLE', 'ONLINE'].includes(status)
  const unavailable = raw.online === false || ['SERVICE_UNAVAILABLE', 'UNAVAILABLE', 'OFFLINE'].includes(status)
  return {
    status: available ? 'ready' : unavailable ? 'unavailable' : 'needs_attention',
    available,
    message: available ? '服务可用' : unavailable ? '服务暂不可用' : '服务状态需要确认',
    technicalDetail: {
      rawStatus: status || undefined,
      rawReason: typeof raw.message === 'string' ? raw.message : undefined,
      detail: { latencyMs: typeof raw.latency_ms === 'number' ? raw.latency_ms : null, raw: raw.raw ?? null },
    },
  }
}
