import type { AgentRouteResponse } from '@/api/agentRouting'
import type { AssistantExecutionPresentation, AssistantExecutionStage } from '@/domain/assistant'
import type { UserSemanticStatus } from '@/domain/status'
import { mapEligibilityForUser } from './eligibility'
import { mapTaskStatus } from './taskStatus'
import { presentAssistantText } from './assistantText'

const RANGE_PATTERN = /(\d+(?:\.\d+)?)\s*(?:～|~|–|—|-)\s*(\d+(?:\.\d+)?)\s*kg\s*\/\s*(?:亩|mu)/i
const TOOL_COPY: Record<string, { label: string; working: string; complete: string }> = {
  cultivation: { label: '栽培方案工具', working: '正在制定栽培方案', complete: '栽培方案已生成' },
  phenology: { label: '生育期预测工具', working: '正在预测生育进程', complete: '生育期预测已完成' },
  rgb_fertilization: { label: 'RGB 追肥工具', working: '正在生成追肥处方', complete: '追肥处方已生成' },
  multispectral_fertilization: { label: '多光谱追肥工具', working: '正在生成追肥处方', complete: '追肥处方已生成' },
  satellite_fertilization: { label: '卫星追肥工具', working: '正在生成追肥处方', complete: '追肥处方已生成' },
}

function toolSelection(raw: AgentRouteResponse, query: string) {
  const decision = raw.orchestration_decision
  if (!decision) return null
  if (['ANSWER_WITHOUT_TOOL', 'READ_EXISTING_RESULT', 'QUERY_STATUS'].includes(decision.decision_type)) return null
  const choices = decision.decision_type === 'NEEDS_USER_CHOICE'
    ? decision.candidate_tools.filter(item => item.eligible).map(item => ({ toolKey: item.tool_key, label: item.user_label, dataLabel: item.data_source_label, available: true }))
    : []
  if (decision.decision_type === 'REUSE_EXISTING_RESULT') {
    return { title: '复用已有可信结果', message: decision.human_explanation, explicitChoice: false, ambiguousCandidates: false, choices }
  }
  if (decision.decision_type === 'NEEDS_USER_CHOICE') {
    return { title: '需要选择一种分析方式', message: decision.human_explanation, explicitChoice: false, ambiguousCandidates: true, choices }
  }
  if (decision.explicit_tool_requested) {
    return { title: decision.decision_type === 'EXECUTE_SELECTED_TOOL' ? '已尊重你的工具选择' : '指定工具暂不能执行', message: decision.human_explanation, explicitChoice: true, ambiguousCandidates: false, choices }
  }
  return { title: decision.decision_type === 'EXECUTE_SELECTED_TOOL' ? '已完成受控工具决策' : '当前没有可执行工具', message: decision.human_explanation, explicitChoice: false, ambiguousCandidates: false, choices }
}

export function parseUserRangeKgPerMu(query: string): { min: number; max: number } | null {
  const match = query.match(RANGE_PATTERN)
  if (!match) return null
  const min = Number(match[1])
  const max = Number(match[2])
  return Number.isFinite(min) && Number.isFinite(max) && min >= 0 && min <= max ? { min, max } : null
}

export function pendingAssistantExecution(query = ''): AssistantExecutionPresentation {
  return {
    status: 'working',
    title: '正在处理农业任务',
    message: '系统正在检查当前田块、可用数据和分析条件。',
    stages: [{ id: 'preparing', label: '正在准备', status: 'working' }],
    requestedRangeKgPerMu: parseUserRangeKgPerMu(query),
    canRetry: false,
    technicalItems: [],
    technicalDetail: { rawStatus: 'PENDING' },
  }
}

export function blockedAssistantExecution(message: string): AssistantExecutionPresentation {
  return {
    status: 'needs_attention',
    title: '这项分析需要先处理数据',
    message,
    stages: [{ id: 'asset-selection', label: '需要选择分析数据', status: 'needs_attention' }],
    requestedRangeKgPerMu: null,
    canRetry: false,
    technicalItems: [],
    technicalDetail: { rawStatus: 'NOT_STARTED' },
  }
}

export function failedAssistantExecution(): AssistantExecutionPresentation {
  return {
    status: 'failed',
    title: '这次处理没有完成',
    message: '请求未能完成，可以稍后重试。',
    stages: [{ id: 'failed', label: '处理失败', status: 'failed' }],
    requestedRangeKgPerMu: null,
    canRetry: true,
    technicalItems: [],
    technicalDetail: { rawStatus: 'FAILED' },
  }
}

function userStageLabel(raw: string, toolKey?: string): string {
  const key = raw.toUpperCase()
  if (/CREATE|QUEUE|PENDING/.test(key)) return '正在准备'
  if (/RUN|PROCESS|ANALY/.test(key)) return TOOL_COPY[toolKey || '']?.working || '正在分析'
  if (/SUCCEED|SUCCESS|FINISH|COMPLETE/.test(key)) return '已完成'
  if (/FAIL|ERROR/.test(key)) return '处理失败'
  return '正在处理'
}

function executionStatus(raw: AgentRouteResponse): UserSemanticStatus {
  const decision = raw.orchestration_decision
  if (decision?.decision_type === 'READ_EXISTING_RESULT') return raw.result_ids.length && decision.artifact_readability !== 'UNREADABLE' ? 'complete' : 'needs_attention'
  if (decision?.decision_type === 'QUERY_STATUS') return 'complete'
  if (decision?.decision_type === 'INTENT_CONFLICT' || decision?.decision_type === 'NOT_COMPOSABLE') return 'needs_attention'
  if (decision?.decision_type === 'REUSE_EXISTING_RESULT') return 'complete'
  if (decision?.decision_type === 'NEEDS_USER_CHOICE' || decision?.decision_type === 'NO_ELIGIBLE_TOOL') {
    const reasonCodes = raw.eligibility.flatMap(item => item.reason_codes)
    return reasonCodes.some(code => code.toUpperCase() === 'SERVICE_UNAVAILABLE') ? 'unavailable' : 'needs_attention'
  }
  if (decision?.decision_type === 'ANSWER_WITHOUT_TOOL') return 'complete'
  if (decision?.decision_type === 'EXECUTE_SELECTED_TOOL') {
    if (decision.submitted === false) return 'needs_attention'
    const mapped = mapTaskStatus(raw.execution_status)
    return raw.result_ids.length ? 'complete' : mapped.status
  }
  const reasonCodes = raw.eligibility.flatMap(item => item.reason_codes)
  if (reasonCodes.some(code => code.toUpperCase() === 'SERVICE_UNAVAILABLE')) return 'unavailable'
  if (raw.eligibility.some(item => !item.eligible)) return 'needs_attention'
  const mapped = mapTaskStatus(raw.execution_status)
  if (mapped.status === 'needs_attention' && raw.result_ids.length) return 'complete'
  return mapped.status
}

function userMessage(raw: AgentRouteResponse, status: UserSemanticStatus): string {
  if (raw.orchestration_decision?.human_explanation) return presentAssistantText(raw.orchestration_decision.human_explanation)
  const reasons = raw.eligibility.flatMap(item => item.reason_codes.map(code => code.toUpperCase()))
  if (reasons.includes('BAND_MAPPING_UNRESOLVED')) {
    return '当前无法可靠确认影像波段信息，为避免生成错误处方，系统没有继续执行。'
  }
  if (reasons.some(reason => /ASSET|IMAGERY/.test(reason))) return '还缺少可用于分析的影像。'
  if (status === 'unavailable') return '相关分析服务暂不可用。'
  if (status === 'failed') return '这次处理没有完成。'
  if (status === 'needs_attention') return '还需要处理数据条件，系统没有继续执行。'
  if (status === 'complete') return presentAssistantText(raw.answer) || '本次分析已经完成。'
  return '系统正在检查数据并执行分析。'
}

export function mapAssistantExecution(raw: AgentRouteResponse, query = ''): AssistantExecutionPresentation {
  const status = executionStatus(raw)
  const reasonCodes = raw.eligibility.flatMap(item => item.reason_codes.map(code => code.toUpperCase()))
  const unresolvedBands = reasonCodes.includes('BAND_MAPPING_UNRESOLVED')
  const stages: AssistantExecutionStage[] = []
  if (raw.orchestration_decision?.decision_type === 'READ_EXISTING_RESULT') {
    stages.push({ id: 'read-result', label: status === 'complete' ? '已读取原结果，本次未创建任务' : '原结果暂不可读', status })
  } else if (raw.orchestration_decision?.decision_type === 'REUSE_EXISTING_RESULT') {
    stages.push({ id: 'reuse-result', label: '已确认并复用可信结果', status: 'complete' })
  } else if (raw.orchestration_decision?.decision_type === 'NEEDS_USER_CHOICE') {
    stages.push({ id: 'choose-tool', label: '等待选择分析方式', status: 'needs_attention' })
  }
  if (raw.selected_algorithms.length && !['READ_EXISTING_RESULT', 'REUSE_EXISTING_RESULT', 'QUERY_STATUS'].includes(raw.orchestration_decision?.decision_type || '')) {
    stages.push({ id: 'routing', label: '已确认工具选择', status: 'complete' })
  }
  for (const item of raw.eligibility) {
    const mapped = mapEligibilityForUser({ eligible: item.eligible, reasonCodes: item.reason_codes })
    stages.push({
      id: `eligibility-${item.algorithm_key}`,
      label: item.eligible ? '数据检查通过' : mapped.status === 'unavailable' ? '分析服务暂不可用' : '数据需要处理',
      status: mapped.status,
      detail: item.eligible ? '当前数据可进入分析。' : userMessage(raw, mapped.status),
    })
  }
  for (const step of raw.execution_steps) {
    const mapped = mapTaskStatus(step.status)
    stages.push({ id: `execution-${step.step_id}`, label: userStageLabel(step.status, step.algorithm_key), status: mapped.status })
  }
  if (!stages.length) stages.push({ id: 'preparing', label: '正在准备', status })

  const technicalItems = [
    { label: 'Routing', value: raw.task_type || 'UNKNOWN' },
    { label: 'Execution status', value: raw.execution_status || 'UNKNOWN' },
    ...(raw.orchestration_decision ? [
      { label: 'Decision', value: raw.orchestration_decision.decision_type },
      ...raw.orchestration_decision.decision_basis.map(value => ({ label: 'Decision basis', value })),
    ] : []),
    ...raw.selected_algorithms.map(value => ({ label: 'Tool', value })),
    ...raw.eligibility.flatMap(item => item.reason_codes.map(value => ({ label: 'Eligibility', value }))),
    ...raw.task_ids.map(value => ({ label: 'Task ID', value })),
    ...raw.result_ids.map(value => ({ label: 'Result ID', value })),
  ]

  const primaryTool = raw.selected_algorithms[0]
  const primaryCopy = TOOL_COPY[primaryTool]
  const decisionType = raw.orchestration_decision?.decision_type
  const title = decisionType === 'REUSE_EXISTING_RESULT' ? '已找到可复用的可信结果' : decisionType === 'NEEDS_USER_CHOICE' ? '请选择一种分析方式' : raw.orchestration_decision?.fresh_execution_required && status !== 'complete' ? '将重新执行本次分析' : unresolvedBands ? '这张多光谱影像暂时不能用于分析' : status === 'complete' ? primaryCopy?.complete || '分析任务已完成' : status === 'needs_attention' ? '这项分析需要先处理数据' : status === 'unavailable' ? '分析服务暂不可用' : status === 'failed' ? '这次处理没有完成' : primaryCopy?.working || '正在处理农业任务'
  const actionPlan = raw.action_plan?.plan_required ? {
    visible: true,
    mode: 'MULTI_STEP' as const,
    title: '我会这样处理',
    steps: raw.action_plan.steps.map(step => ({ id: step.step_key, label: step.user_label, status: step.status === 'complete' ? 'complete' as const : step.status === 'working' || step.status === 'blocked' ? 'current' as const : 'next' as const })),
  } : null
  return {
    status,
    statusLabel: decisionType === 'READ_EXISTING_RESULT' ? (status === 'complete' ? '已读取' : '暂不可读') : decisionType === 'REUSE_EXISTING_RESULT' ? '已复用' : decisionType === 'QUERY_STATUS' ? '已查询' : undefined,
    title: decisionType === 'READ_EXISTING_RESULT' ? (status === 'complete' ? '已读取指定的历史结果' : '指定结果暂不可读') : decisionType === 'QUERY_STATUS' ? '已查询任务状态' : title,
    message: userMessage(raw, status),
    stages,
    requestedRangeKgPerMu: parseUserRangeKgPerMu(query),
    canRetry: status === 'failed' || status === 'unavailable',
    technicalItems,
    technicalDetail: { rawStatus: raw.execution_status, rawCode: raw.task_type, rawReason: raw.blocked_reasons.join(', ') || undefined },
    toolSelection: toolSelection(raw, query),
    dataReadiness: raw.eligibility.map(item => ({ label: TOOL_COPY[item.algorithm_key]?.label || '专业数据', value: item.eligible ? '可用于分析' : item.reason_codes.some(code => code.toUpperCase() === 'BAND_MAPPING_UNRESOLVED') ? '波段信息待确认' : item.reason_codes.some(code => code.toUpperCase() === 'SERVICE_UNAVAILABLE') ? '服务暂不可用' : '需要处理' })),
    actionPlan,
  }
}
