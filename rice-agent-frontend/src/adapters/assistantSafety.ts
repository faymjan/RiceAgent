import type { AssistantSafetyPresentation } from '@/domain/assistant'
import { presentAssistantText } from './assistantText'

export interface AnswerSafetyAdapterInput {
  compliant: boolean
  blocked_actions: string[]
  missingFields?: string[]
  answerSafetyStatus?: string
  answerViolations?: string[]
  answerBoundary?: { boundary_summary: string; user_action_hint: string } | null
}

export function mapAnswerSafetyForUser(result: AnswerSafetyAdapterInput): AssistantSafetyPresentation {
  const rawStatus = result.answerSafetyStatus || (result.compliant ? 'safe' : 'blocked')
  const needsNotice = !result.compliant || rawStatus.toLowerCase() === 'sanitized' || Boolean(result.answerViolations?.length || result.blocked_actions.length)
  const missingLabels: Record<string, string> = {
    farm_id: '农场',
    field_id: '田块',
    season_id: '生产季',
    asset_id: '可用影像',
    field_imagery: '田块影像',
    '田块影像': '田块影像',
    band_mapping: '可靠波段信息',
  }
  const missing = (result.missingFields?.filter(Boolean) ?? []).map(value => missingLabels[value] || '必要的田块数据')
  return {
    needsNotice,
    title: needsNotice ? '这次回答受到安全边界保护' : '回答已通过安全检查',
    message: needsNotice
      ? presentAssistantText(result.answerBoundary?.boundary_summary) || '当前条件不足以给出精确结论或可直接执行的处方。'
      : '本次回答已完成必要的安全检查。',
    nextAction: presentAssistantText(result.answerBoundary?.user_action_hint) || (missing.length ? `还需要补充：${[...new Set(missing)].join('、')}` : '可以补充田块数据后继续询问。'),
    technicalItems: [
      { label: 'Answer safety', value: rawStatus },
      ...(result.answerViolations?.map(value => ({ label: 'Safety violation', value })) ?? []),
      ...result.blocked_actions.map(value => ({ label: 'Blocked action', value })),
    ],
  }
}
