import type { TaskPresentation } from '@/domain/task'
import type { ResultPresentation } from '@/domain/result'
import type { AlgorithmRegistryTask } from '@/types/algorithms'
import { mapTaskStatus } from './taskStatus'
import { algorithmPresentation } from './algorithmPresentation'
import { presentAssistantText } from './assistantText'

export interface TaskContextLabels { field?: string; season?: string }

function diagnosticText(task: AlgorithmRegistryTask) {
  return [task.blocker_code, task.integration_status, task.message, task.error_message, JSON.stringify(task.raw_response || {})].filter(Boolean).join(' ')
}

function isBandMappingUnresolved(task: AlgorithmRegistryTask) {
  return /BAND_MAPPING_UNRESOLVED/i.test(diagnosticText(task))
}

function taskMessage(task: AlgorithmRegistryTask, status: ReturnType<typeof mapTaskStatus>['status']) {
  if (isBandMappingUnresolved(task)) return '这张多光谱影像暂时不能用于分析。当前无法可靠确认波段信息，因此系统没有继续生成处方。'
  if (status === 'failed') return '这次处理没有完成。'
  if (status === 'working') return '任务正在按授权范围处理，请稍后查看最新状态。'
  if (status === 'complete') return '任务执行已经完成；是否已有成果仍以真实、匹配且授权的结果为准。'
  if (status === 'unavailable') return '相关分析服务暂不可用。'
  return presentAssistantText(task.message) || '当前任务需要先处理数据条件。'
}

function statusLabel(status: ReturnType<typeof mapTaskStatus>['status']) {
  return ({ working: '处理中', complete: '已完成', needs_attention: '需要处理', unavailable: '暂不可用', failed: '失败', ready: '已准备' } as const)[status]
}

function lifecycleLabel(rawStatus: unknown, mapped: ReturnType<typeof mapTaskStatus>['status']) {
  const key = typeof rawStatus === 'string' ? rawStatus.trim().toUpperCase() : ''
  const labels: Record<string, string> = {
    SUBMITTING: '提交中', WAITING_REMOTE: '等待远端计算', OUTCOME_UNCONFIRMED: '结果尚未确认',
    CREATED: '已创建', QUEUED: '等待处理', PENDING: '等待处理', WAITING_FOR_ALGORITHM: '等待分析服务',
    PREPARING: '准备输入', VALIDATING: '核验条件', RUNNING: '正在处理', PROCESSING: '正在处理',
    READING_RESULT: '正在核验成果', RESULT_INGESTED: '成果已登记', SUCCEEDED: '执行完成',
    SUCCESS: '执行完成', FINISHED: '执行完成', COMPLETED: '执行完成', FAILED: '执行失败',
    ERROR: '执行失败', BLOCKED: '暂时受阻', CANCELLED: '已取消', SERVICE_UNAVAILABLE: '服务暂不可用',
  }
  return labels[key] || statusLabel(mapped)
}

export function mapTaskForUser(task: AlgorithmRegistryTask, result: ResultPresentation | null = null, labels: TaskContextLabels = {}): TaskPresentation {
  const cancelled = task.status.toLowerCase() === 'cancelled'
  const cancelRequested = !cancelled && !['finished','success','failed','error','result_ingested'].includes(task.status.toLowerCase()) && (task.status.toLowerCase() === 'cancellation_requested' || task.raw_response?.cancel_requested === true)
  const queued = ['registered','created','queued','pending','accepted','waiting_for_algorithm'].includes(task.status.toLowerCase())
  const bandUnresolved = isBandMappingUnresolved(task)
  const mapped = bandUnresolved ? mapTaskStatus('NOT_ELIGIBLE', 'BAND_MAPPING_UNRESOLVED') : mapTaskStatus(task.status, task.error_message || task.blocker_code)
  const algorithm = algorithmPresentation(task.algorithm_key || task.algorithm_id)
  const lifecycle = (task.lifecycle_events || []).map(event => {
    const state = mapTaskStatus(event.status, event.reason)
    return { id: event.event_id, label: lifecycleLabel(event.status, state.status), occurredAt: event.occurred_at, status: state.status }
  })
  return {
    taskId: task.task_id,
    title: algorithm.task,
    sourceLabel: algorithm.source,
    status: mapped.status,
    statusLabel: cancelled ? '已取消' : cancelRequested ? '取消已请求' : queued ? '等待执行' : String(task.status) === 'outcome_unconfirmed' ? '结果尚未确认' : statusLabel(mapped.status),
    message: cancelled ? '任务已确认取消。' : cancelRequested ? '取消请求已受理，正在等待算法确认；任务尚未确认取消。' : queued ? '任务已受理并等待执行，尚未生成结果。' : String(task.status) === 'outcome_unconfirmed' ? '原请求结果尚未确认，请先核对原任务，勿重复创建。' : taskMessage(task, mapped.status),
    fieldLabel: labels.field || (task.field_id ? '已授权田块' : '未关联田块'),
    seasonLabel: labels.season || (task.season_id ? '已授权生产季' : '未关联生产季'),
    createdAt: task.created_at,
    updatedAt: task.finished_at || task.started_at || task.created_at,
    progress: Math.max(0, Math.min(100, Number(task.pct) || 0)),
    lifecycle,
    result,
    technicalItems: [
      { label: 'Tool', value: String(task.algorithm_key || task.algorithm_id) },
      { label: 'Task ID', value: task.task_id },
      { label: 'Task status', value: task.status },
      { label: 'Eligibility', value: bandUnresolved ? 'NOT_ELIGIBLE' : String(task.integration_status || 'NOT_REPORTED') },
      { label: 'Routing', value: `${task.source_system} / ${task.source_module}` },
      ...(task.blocker_code ? [{ label: 'Technical reason', value: task.blocker_code }] : []),
      ...(task.lifecycle_events || []).map(event => ({ label: 'Lifecycle', value: `${event.occurred_at} · ${event.status}${event.reason ? ` · ${event.reason}` : ''}` })),
      ...Object.entries(task.runtime_source_identity || {}).map(([key, value]) => ({ label: 'Provider / Runtime', value: `${key}: ${String(value)}` })),
    ],
  }
}
