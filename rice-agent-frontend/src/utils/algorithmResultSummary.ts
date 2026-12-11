import type {
  AlgorithmRegistryResultResponse,
  AlgorithmRegistryTask,
  AlgorithmRegistryTaskListItem,
} from '@/types/algorithms'
import type {
  AgentContextAlgorithmResultSummary,
  AgentContextAlgorithmTaskSummary,
} from '@/types/agentContext'
import type { AlgorithmResultContextSummary } from '@/types/api'

export type AlgorithmResultAvailability = 'ready' | 'limited' | 'running' | 'failed' | 'missing' | 'unknown'
export type AlgorithmResultSummarySeverity = 'success' | 'info' | 'warning' | 'danger'

export interface AlgorithmResultSummaryInput {
  task?: AlgorithmRegistryTask | AlgorithmRegistryTaskListItem | AgentContextAlgorithmTaskSummary | null
  result?: AlgorithmRegistryResultResponse | AgentContextAlgorithmResultSummary | AlgorithmResultContextSummary | null
  status?: string | null
  result_id?: string | null
  has_result?: boolean | null
  numeric_result_allowed?: boolean | null
  warnings?: string[] | null
  blocked_actions?: string[] | null
  result_files_count?: number | null
}

export interface ExplainableAlgorithmResultSummary {
  statusLabel: string
  availability: AlgorithmResultAvailability
  canUseAsEvidence: boolean
  canUseForNumericPrescription: boolean
  summaryTitle: string
  summaryText: string
  allowedUses: string[]
  blockedUses: string[]
  userMessage: string
  severity: AlgorithmResultSummarySeverity
  nextStepLabel?: string
  nextStepHint?: string
}

export function buildAlgorithmResultSummary(input: AlgorithmResultSummaryInput): ExplainableAlgorithmResultSummary {
  const status = normalizeStatus(input.status ?? taskStatus(input.task) ?? resultStatus(input.result))
  const resultId = normalizeText(input.result_id ?? taskResultId(input.task) ?? resultIdFromResult(input.result))
  const hasResult =
    Boolean(resultId) ||
    input.has_result === true ||
    taskHasResult(input.task) === true ||
    resultHasRecord(input.result)
  const numericAllowed = Boolean(
    input.numeric_result_allowed ??
    taskNumericAllowed(input.task) ??
    resultNumericAllowed(input.result) ??
    false,
  )

  if (status === 'queued' || status === 'pending' || status === 'waiting_for_algorithm') {
    return {
      statusLabel: status === 'waiting_for_algorithm' ? '等待结果' : '排队中',
      availability: 'running',
      canUseAsEvidence: false,
      canUseForNumericPrescription: false,
      summaryTitle: '算法任务正在排队',
      summaryText: '算法任务已创建，正在等待算法结果写入业务侧结果登记。',
      allowedUses: ['可说明任务状态。'],
      blockedUses: ['不能作为正式算法结果。', '不能输出处方量。'],
      userMessage: '算法任务已创建，完成前不能作为正式结果。',
      severity: 'info',
      nextStepLabel: '查看任务进度',
      nextStepHint: '请前往算法任务中心查看进度。',
    }
  }

  if (status === 'running' || status === 'processing') {
    return {
      statusLabel: '运行中',
      availability: 'running',
      canUseAsEvidence: false,
      canUseForNumericPrescription: false,
      summaryTitle: '算法正在处理',
      summaryText: '算法正在处理，完成前不能作为正式结果。',
      allowedUses: ['可说明任务正在运行。'],
      blockedUses: ['不能输出处方图结论。', '不能输出 kg/亩 等施肥量。'],
      userMessage: '算法任务正在处理，完成前不能作为正式结果。',
      severity: 'info',
      nextStepLabel: '查看任务进度',
      nextStepHint: '请前往算法任务中心查看进度。',
    }
  }

  if (status === 'failed' || status === 'error') {
    return {
      statusLabel: '失败',
      availability: 'failed',
      canUseAsEvidence: false,
      canUseForNumericPrescription: false,
      summaryTitle: '算法任务失败',
      summaryText: '算法任务失败，不能作为正式结果。',
      allowedUses: ['可查看失败原因。'],
      blockedUses: ['不能用于处方。', '不能用于结论判断。'],
      userMessage: '算法任务失败，不能作为正式结果。',
      severity: 'danger',
      nextStepLabel: '查看失败原因',
      nextStepHint: '请前往算法任务中心查看失败原因，必要时重新发起。',
    }
  }

  if (status === 'cancelled') {
    return {
      statusLabel: '已取消',
      availability: 'missing',
      canUseAsEvidence: false,
      canUseForNumericPrescription: false,
      summaryTitle: '算法任务已取消',
      summaryText: '算法任务已取消，不能作为正式结果。',
      allowedUses: ['可说明任务已取消。'],
      blockedUses: ['不能用于处方。', '不能用于结论判断。'],
      userMessage: '算法任务已取消，不能作为正式结果。',
      severity: 'warning',
      nextStepLabel: '查看任务追溯',
      nextStepHint: '请前往算法任务中心查看任务追溯信息。',
    }
  }

  if (status === 'result_ingested' && !resultId && !hasResult) {
    return missingResultSummary('任务状态显示结果已接收，但没有可追溯 result_id，不能作为可信算法结果。')
  }

  if ((status === 'finished' || status === 'completed') && !resultId && !hasResult) {
    return missingResultSummary('任务状态已结束，但没有可追溯 result_id，不能作为可信算法结果。')
  }

  if (resultId && !numericAllowed) {
    return {
      statusLabel: '仅限解释性分析',
      availability: 'limited',
      canUseAsEvidence: true,
      canUseForNumericPrescription: false,
      summaryTitle: '结果可追溯但数值受限',
      summaryText: '已有可追溯 result_id，但当前结果不允许作为正式数值处方输出。',
      allowedUses: ['可用于解释任务状态。', '可查看安全结果摘要。', '可辅助判断数据是否可用。'],
      blockedUses: ['不可输出 kg/亩 等施肥量。', '不可作为处方图执行依据。'],
      userMessage: '当前已有 result_id，但结果不允许作为正式数值处方输出。',
      severity: 'warning',
      nextStepLabel: '查看任务详情',
      nextStepHint: '请查看任务详情或安全结果摘要。',
    }
  }

  if (resultId && numericAllowed) {
    return {
      statusLabel: '可信结果可用',
      availability: 'ready',
      canUseAsEvidence: true,
      canUseForNumericPrescription: true,
      summaryTitle: '可信结果可用',
      summaryText: '当前存在可追溯 result_id，且允许数值结果输出。仍需在回答中保留风险提醒和适用边界。',
      allowedUses: ['可用于受控结果解释。', '可核对 result_id、风险提示和结果摘要。'],
      blockedUses: ['不能超出算法输出范围编造额外结论。'],
      userMessage: '当前存在可信 result_id，可用于受控结果解释。',
      severity: 'success',
      nextStepLabel: '查看可信结果摘要',
      nextStepHint: '请查看任务详情中的结果摘要和安全边界。',
    }
  }

  if (hasResult && !resultId) {
    return missingResultSummary('已有结果状态，但缺少可追溯 result_id，不能作为可信算法结果。')
  }

  return {
    statusLabel: '暂无算法结果',
    availability: 'unknown',
    canUseAsEvidence: false,
    canUseForNumericPrescription: false,
    summaryTitle: '暂无算法结果',
    summaryText: '当前没有可用算法任务或结果。',
    allowedUses: ['可说明当前没有可用算法结果。'],
    blockedUses: ['不能输出正式结果。', '不能输出数值处方。'],
    userMessage: '当前没有可用算法任务或结果。',
    severity: 'warning',
    nextStepLabel: '发起算法任务',
    nextStepHint: '如有合适影像，可先发起算法任务。',
  }
}

function missingResultSummary(summaryText: string): ExplainableAlgorithmResultSummary {
  return {
    statusLabel: '缺少可信结果',
    availability: 'missing',
    canUseAsEvidence: false,
    canUseForNumericPrescription: false,
    summaryTitle: '缺少可信结果',
    summaryText,
    allowedUses: ['可说明任务状态。'],
    blockedUses: ['不能输出正式结果。', '不能输出数值处方。'],
    userMessage: '当前没有可信 result_id，不能作为正式算法结果使用。',
    severity: 'warning',
    nextStepLabel: '查看任务详情',
    nextStepHint: '请前往算法任务中心确认结果登记状态。',
  }
}

function taskStatus(task: AlgorithmResultSummaryInput['task']) {
  return task?.status ?? null
}

function taskHasResult(task: AlgorithmResultSummaryInput['task']) {
  return task && 'has_result' in task ? task.has_result : null
}

function taskResultId(task: AlgorithmResultSummaryInput['task']) {
  return task && 'result_id' in task ? task.result_id : null
}

function taskNumericAllowed(task: AlgorithmResultSummaryInput['task']) {
  return task && 'numeric_result_allowed' in task ? task.numeric_result_allowed : null
}

function resultStatus(result: AlgorithmResultSummaryInput['result']) {
  return result?.status ?? null
}

function resultHasRecord(result: AlgorithmResultSummaryInput['result']) {
  if (!result) return false
  if ('result' in result) return Boolean(result.result)
  if ('has_result' in result) return Boolean(result.has_result)
  return Boolean(resultIdFromResult(result))
}

function resultIdFromResult(result: AlgorithmResultSummaryInput['result']) {
  if (!result) return null
  if ('result' in result) return result.result?.id ?? null
  if ('result_id' in result) return result.result_id ?? null
  return null
}

function resultNumericAllowed(result: AlgorithmResultSummaryInput['result']) {
  if (!result) return null
  if ('numeric_result_allowed' in result) return result.numeric_result_allowed
  return null
}

function normalizeStatus(value: string | null | undefined) {
  const normalized = normalizeText(value).toLowerCase()
  if (normalized === 'completed') return 'completed'
  if (normalized === 'finished') return 'finished'
  if (normalized === 'result_ingested') return 'result_ingested'
  if (normalized === 'waiting_for_algorithm') return 'waiting_for_algorithm'
  if (normalized === 'cancelled') return 'cancelled'
  if (normalized === 'failed') return 'failed'
  if (normalized === 'error') return 'error'
  if (normalized === 'queued') return 'queued'
  if (normalized === 'pending') return 'pending'
  if (normalized === 'running') return 'running'
  if (normalized === 'processing') return 'processing'
  return normalized || 'unknown'
}

function normalizeText(value: string | null | undefined) {
  return value?.trim() ?? ''
}
