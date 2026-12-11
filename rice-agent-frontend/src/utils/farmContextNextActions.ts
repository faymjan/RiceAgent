import type {
  AgentContextAlgorithmResultSummary,
  AgentContextAlgorithmTaskSummary,
  AgentContextImageryAssetSummary,
  AgentContextPack,
} from '@/types/agentContext'

export type FarmContextNextActionSeverity = 'info' | 'warning' | 'danger' | 'success'
export type FarmContextNextActionType = 'navigate' | 'hint' | 'disabled'
export type FarmContextNextActionTarget = 'imagery' | 'algorithm-tasks'

export interface FarmContextNextAction {
  id: string
  label: string
  description: string
  severity: FarmContextNextActionSeverity
  actionType: FarmContextNextActionType
  target?: FarmContextNextActionTarget
  params?: Record<string, string>
}

interface BuildFarmContextNextActionOptions {
  canNavigateToImagery?: boolean
  canNavigateToAlgorithmTasks?: boolean
  maxActions?: number
}

const RUNNING_STATUSES = new Set(['queued', 'pending', 'running', 'processing'])
const FAILED_STATUSES = new Set(['failed', 'error'])

export function buildFarmContextNextActions(
  contextPack: AgentContextPack | null | undefined,
  options: BuildFarmContextNextActionOptions = {},
): FarmContextNextAction[] {
  const maxActions = options.maxActions ?? 5
  const actions: FarmContextNextAction[] = []

  const scope = contextPack?.scope
  const farmId = normalizeText(scope?.farm_id)
  const fieldId = normalizeText(scope?.field_id)
  const soilSampleCount = contextPack?.soil?.sample_count ?? 0
  const imageryAssetCount = contextPack?.imagery?.asset_count ?? contextPack?.imagery?.latest_assets?.length ?? 0
  const imageryAssets = contextPack?.imagery?.latest_assets ?? []
  const latestRgbWithoutTask = imageryAssets.find((asset) => isRgbAsset(asset) && !asset.has_algorithm_task)
  const latestTask = firstRealTask(contextPack?.algorithm_results?.latest_tasks)
  const latestResult = firstRealResult(contextPack?.algorithm_results?.latest_results)
  const resultFromTask = latestTask?.result_id ? latestTask : null
  const hasTrustedResultId = Boolean(latestResult?.result_id || resultFromTask?.result_id)
  const numericAllowed =
    latestResult?.numeric_result_allowed ??
    resultFromTask?.numeric_result_allowed ??
    contextPack?.algorithm_results?.numeric_result_allowed ??
    false
  const taskStatus = normalizeText(latestTask?.status).toLowerCase()

  if (!farmId || !fieldId) {
    actions.push({
      id: 'select-authorized-field',
      label: '选择授权田块',
      description: '请先选择基地负责人有权限的农场和田块，再加载安全上下文。',
      severity: 'warning',
      actionType: 'hint',
    })
  }

  if (latestTask && RUNNING_STATUSES.has(taskStatus)) {
    actions.push(taskAction({
      id: 'view-running-task',
      label: '查看任务进度',
      description: '算法任务正在处理，完成并登记 result_id 前不能作为正式结果。',
      severity: 'info',
      task: latestTask,
      canNavigate: options.canNavigateToAlgorithmTasks,
    }))
  }

  if (latestTask && FAILED_STATUSES.has(taskStatus)) {
    actions.push(taskAction({
      id: 'view-failed-task',
      label: '查看失败原因',
      description: '算法任务失败，不能作为正式结果。请查看任务详情或重新发起。',
      severity: 'danger',
      task: latestTask,
      canNavigate: options.canNavigateToAlgorithmTasks,
    }))
  }

  if (hasTrustedResultId && numericAllowed === false) {
    actions.push(taskAction({
      id: 'explain-only-result',
      label: '仅可解释性分析',
      description: '当前结果不允许作为数值处方输出，可查看任务详情和安全结果摘要。',
      severity: 'warning',
      task: latestTask ?? undefined,
      result: latestResult ?? undefined,
      canNavigate: options.canNavigateToAlgorithmTasks,
    }))
  }

  if (hasTrustedResultId && numericAllowed === true) {
    actions.push(taskAction({
      id: 'view-trusted-result',
      label: '查看可信结果',
      description: '当前存在可信 result_id，可查看结果摘要并用于受控解释。',
      severity: 'success',
      task: latestTask ?? undefined,
      result: latestResult ?? undefined,
      canNavigate: options.canNavigateToAlgorithmTasks,
    }))
  }

  if (!hasTrustedResultId && !latestTask) {
    actions.push({
      id: 'missing-result-id',
      label: '暂无可信结果',
      description: '当前没有 result_id，不能输出正式算法结果或数值处方。',
      severity: 'warning',
      actionType: 'hint',
    })
  }

  if (latestRgbWithoutTask) {
    actions.push({
      id: 'start-rgb-analysis',
      label: '发起 RGB 分析',
      description: '已有 RGB 影像，可前往影像详情发起 RGB by asset 分析。',
      severity: 'info',
      actionType: options.canNavigateToImagery ? 'navigate' : 'hint',
      target: options.canNavigateToImagery ? 'imagery' : undefined,
      params: latestRgbWithoutTask.asset_id ? { asset_id: latestRgbWithoutTask.asset_id } : undefined,
    })
  } else if (imageryAssetCount === 0) {
    actions.push({
      id: 'upload-imagery',
      label: '上传影像资产',
      description: '当前田块暂无影像，无法发起基于影像的算法分析。',
      severity: 'info',
      actionType: options.canNavigateToImagery ? 'navigate' : 'hint',
      target: options.canNavigateToImagery ? 'imagery' : undefined,
    })
  }

  if (soilSampleCount === 0) {
    actions.push({
      id: 'add-soil-samples',
      label: '补充土壤采样',
      description: '当前田块暂无土壤样本，智能分析只能给出通用建议。',
      severity: 'info',
      actionType: 'hint',
    })
  } else if (soilSampleCount <= 1) {
    actions.push({
      id: 'soil-trend-not-ready',
      label: '土壤趋势不足',
      description: '当前样本不足以形成趋势判断。',
      severity: 'info',
      actionType: 'hint',
    })
  }

  if (!hasTrustedResultId && latestTask && !RUNNING_STATUSES.has(taskStatus) && !FAILED_STATUSES.has(taskStatus)) {
    actions.push({
      id: 'task-missing-result',
      label: '暂无可信结果',
      description: '已有任务但尚未登记可信 result_id，不能当作正式算法结果。',
      severity: 'warning',
      actionType: options.canNavigateToAlgorithmTasks ? 'navigate' : 'hint',
      target: options.canNavigateToAlgorithmTasks ? 'algorithm-tasks' : undefined,
      params: latestTask.task_id ? { task_id: latestTask.task_id } : undefined,
    })
  }

  return uniqueById(actions).slice(0, maxActions)
}

function taskAction(input: {
  id: string
  label: string
  description: string
  severity: FarmContextNextActionSeverity
  task?: AgentContextAlgorithmTaskSummary
  result?: AgentContextAlgorithmResultSummary
  canNavigate?: boolean
}): FarmContextNextAction {
  const taskId = normalizeText(input.task?.task_id || input.result?.task_id)
  return {
    id: input.id,
    label: input.label,
    description: input.description,
    severity: input.severity,
    actionType: input.canNavigate && taskId ? 'navigate' : 'hint',
    target: input.canNavigate && taskId ? 'algorithm-tasks' : undefined,
    params: taskId ? { task_id: taskId } : undefined,
  }
}

function firstRealTask(tasks: AgentContextAlgorithmTaskSummary[] | null | undefined) {
  return tasks?.find((task) => normalizeText(task.task_id)) ?? null
}

function firstRealResult(results: AgentContextAlgorithmResultSummary[] | null | undefined) {
  return results?.find((result) => normalizeText(result.result_id)) ?? null
}

function isRgbAsset(asset: AgentContextImageryAssetSummary) {
  const sensorType = normalizeText(asset.sensor_type).toLowerCase().replace('-', '_')
  return sensorType === 'rgb' || sensorType.startsWith('rgb_')
}

function normalizeText(value: string | null | undefined) {
  return value?.trim() ?? ''
}

function uniqueById(actions: FarmContextNextAction[]) {
  const seen = new Set<string>()
  return actions.filter((action) => {
    if (seen.has(action.id)) return false
    seen.add(action.id)
    return true
  })
}
