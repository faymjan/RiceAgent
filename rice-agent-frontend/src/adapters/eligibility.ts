import type { TechnicalDetail, UserSemanticStatus } from '@/domain/status'

export interface EligibilityForUser {
  status: UserSemanticStatus
  eligible: boolean
  message: string
  technicalDetail: TechnicalDetail
}

export function mapEligibilityForUser(input: { eligible?: boolean; code?: unknown; reason?: unknown; reasonCodes?: unknown }): EligibilityForUser {
  const code = typeof input.code === 'string' ? input.code.trim().toUpperCase() : ''
  const reasons = Array.isArray(input.reasonCodes)
    ? input.reasonCodes.filter((item): item is string => typeof item === 'string')
    : []
  const reason = typeof input.reason === 'string' ? input.reason : reasons.join(', ')
  const effectiveCode = code || reasons[0]?.toUpperCase() || (input.eligible ? 'ELIGIBLE' : 'NOT_ELIGIBLE')
  const technicalDetail = { rawCode: effectiveCode, rawReason: reason || undefined }

  if (input.eligible === true || effectiveCode === 'ELIGIBLE' || effectiveCode === 'CANDIDATE') {
    return { status: 'ready', eligible: true, message: '可用于分析', technicalDetail }
  }
  if (effectiveCode === 'SERVICE_UNAVAILABLE') {
    return { status: 'unavailable', eligible: false, message: '服务暂不可用', technicalDetail }
  }
  return { status: 'needs_attention', eligible: false, message: '需要处理后才能用于分析', technicalDetail }
}
