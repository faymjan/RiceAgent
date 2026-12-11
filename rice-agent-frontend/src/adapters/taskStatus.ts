import type { TechnicalDetail, UserSemanticStatus } from '@/domain/status'

export interface TaskStatusForUser {
  status: UserSemanticStatus
  stage: string
  executionComplete: boolean
  technicalDetail: TechnicalDetail
}

export function mapTaskStatus(rawStatus: unknown, rawReason?: unknown): TaskStatusForUser {
  const raw = typeof rawStatus === 'string' ? rawStatus.trim() : ''
  const normalized = raw.toUpperCase()
  const reason = typeof rawReason === 'string' ? rawReason : ''
  const technicalDetail = { rawStatus: raw || 'UNKNOWN', rawReason: reason || undefined }

  if (['SUBMITTING', 'WAITING_REMOTE', 'CREATED', 'QUEUED', 'PENDING', 'WAITING_FOR_ALGORITHM', 'RUNNING', 'PROCESSING'].includes(normalized)) {
    return { status: 'working', stage: normalized || 'UNKNOWN', executionComplete: false, technicalDetail }
  }
  if (['SUCCEEDED', 'SUCCESS', 'FINISHED', 'COMPLETED', 'RESULT_INGESTED'].includes(normalized)) {
    return { status: 'complete', stage: normalized, executionComplete: true, technicalDetail }
  }
  if (['FAILED', 'ERROR'].includes(normalized)) {
    return { status: 'failed', stage: normalized, executionComplete: false, technicalDetail }
  }
  if (['SERVICE_UNAVAILABLE', 'UNAVAILABLE'].includes(normalized)) {
    return { status: 'unavailable', stage: normalized, executionComplete: false, technicalDetail }
  }
  return { status: 'needs_attention', stage: normalized || 'UNKNOWN', executionComplete: false, technicalDetail }
}
