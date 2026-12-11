import type { TechnicalDetail, UserSemanticStatus } from '@/domain/status'
import { mapTaskStatus } from './taskStatus'

export interface LifecycleForUser {
  status: UserSemanticStatus
  stage: string
  complete: boolean
  technicalDetail: TechnicalDetail
}

export function mapLifecycleForUser(raw: { status?: unknown; lifecycle_history_status?: unknown; reason?: unknown }): LifecycleForUser {
  const mapped = mapTaskStatus(raw.status, raw.reason)
  const historyStatus = typeof raw.lifecycle_history_status === 'string' ? raw.lifecycle_history_status.toUpperCase() : ''
  if (historyStatus === 'INVALID' || historyStatus === 'LEGACY_INCOMPLETE') {
    return {
      status: 'needs_attention',
      stage: mapped.stage,
      complete: false,
      technicalDetail: { ...mapped.technicalDetail, rawCode: historyStatus },
    }
  }
  return {
    status: mapped.status,
    stage: mapped.stage,
    complete: mapped.executionComplete && (!historyStatus || historyStatus === 'COMPLETE'),
    technicalDetail: { ...mapped.technicalDetail, rawCode: historyStatus || undefined },
  }
}
