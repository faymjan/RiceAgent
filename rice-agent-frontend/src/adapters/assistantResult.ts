import type { AssistantResultPresentation } from '@/domain/assistant'
import type { WorkspaceResult } from '@/types/agentWorkspace'
import { isReadableAuthorizedResultIdentity } from '@/utils/resultReadability'
import { mapArtifactForUser } from './artifact'
import { presentAssistantText } from './assistantText'

const ALGORITHM_LABELS: Record<string, string> = {
  cultivation: '栽培方案', cultivation_plan: '栽培方案', phenology: '生育期分析', rice_phenology: '生育期分析',
  rgb_fertilization: '追肥处方', multispectral_fertilization: '追肥处方', satellite_fertilization: '追肥处方',
  'uav-multispectral-fertilizer': '追肥处方', 'satellite-fertilizer': '追肥处方',
}

function numeric(summary: Record<string, unknown> | null | undefined, keys: string[]): number | null {
  for (const key of keys) {
    const value = summary?.[key]
    if (typeof value === 'number' && Number.isFinite(value)) return value
  }
  return null
}

function formatRate(value: number): string {
  return `${Number.isInteger(value) ? value.toFixed(0) : value.toFixed(2)} kg/亩`
}

export function mapWorkspaceResultForAssistant(result: WorkspaceResult): AssistantResultPresentation {
  const readable = isReadableAuthorizedResultIdentity(result.task_id, {
    responseTaskId: result.task_id,
    resultId: result.result_id,
    resultTaskId: result.task_id,
  })
  const summary = result.summary
  const min = numeric(summary, ['min_rate_kg_per_mu', 'actual_min_rate_kg_per_mu', 'requested_min_rate_kg_per_mu', 'min'])
  const mean = numeric(summary, ['mean_rate_kg_per_mu', 'average_rate_kg_per_mu', 'actual_mean_rate_kg_per_mu', 'mean'])
  const max = numeric(summary, ['max_rate_kg_per_mu', 'actual_max_rate_kg_per_mu', 'requested_max_rate_kg_per_mu', 'max'])
  const metrics = []
  if (mean !== null) metrics.push({ label: '平均施用量', value: formatRate(mean), emphasis: true })
  if (min !== null && max !== null) metrics.push({ label: '执行范围', value: `${formatRate(min).replace(' kg/亩', '')}–${formatRate(max)}` })
  const algorithmKey = String(result.algorithm_key || result.algorithm_id || '').toLowerCase()
  const artifacts = result.files.map(file => {
    const mapped = mapArtifactForUser(file)
    return { id: mapped.id, name: mapped.name, downloadable: readable && mapped.downloadable, downloadUrl: readable && mapped.downloadable ? file.proxy_download_url : null }
  })

  return {
    resultId: result.result_id,
    taskId: result.task_id,
    title: `${ALGORITHM_LABELS[algorithmKey] || '分析结果'}已生成`,
    summary: presentAssistantText(typeof summary?.headline === 'string' ? summary.headline : typeof summary?.summary === 'string' ? summary.summary : '可信结果已登记，可继续查看或下载受控文件。'),
    readable,
    metrics,
    artifacts,
    technicalItems: [
      { label: 'Task ID', value: result.task_id },
      { label: 'Result ID', value: result.result_id },
      { label: 'Result status', value: result.status },
      ...result.files.map(file => ({ label: 'Artifact ID', value: file.file_id })),
    ],
  }
}

export function resolveAuthorizedAssistantResult(
  results: WorkspaceResult[],
  identity: { taskIds: string[]; resultIds: string[] },
): AssistantResultPresentation | null {
  const matched = results.find(result => identity.taskIds.includes(result.task_id) && identity.resultIds.includes(result.result_id))
  if (!matched) return null
  const mapped = mapWorkspaceResultForAssistant(matched)
  return mapped.readable ? mapped : null
}
