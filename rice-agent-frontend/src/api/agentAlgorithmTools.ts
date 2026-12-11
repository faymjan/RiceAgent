import { get, post, put } from './client'
import type {
  AgentAlgorithmCreateTaskRequest,
  AgentAlgorithmCreateTaskResponse,
  AgentAlgorithmRecommendRequest,
  AgentAlgorithmTaskListResponse,
  AgentAlgorithmTaskState,
  AgentAlgorithmToolRecommendation,
  CultivationBatchState,
  CultivationSamplingBindingResponse,
  CultivationSamplingBindingUpsert,
  CultivationSamplingOptionsResponse,
} from '@/types/agentAlgorithmTools'

export function recommendAgentAlgorithmTool(
  payload: AgentAlgorithmRecommendRequest,
  signal?: AbortSignal,
): Promise<AgentAlgorithmToolRecommendation> {
  return post<AgentAlgorithmRecommendRequest, AgentAlgorithmToolRecommendation>(
    '/api/agent/algorithm-tools/recommend',
    payload,
    signal,
  )
}

export function createAgentAlgorithmTask(
  payload: AgentAlgorithmCreateTaskRequest,
  signal?: AbortSignal,
): Promise<AgentAlgorithmCreateTaskResponse> {
  return post<AgentAlgorithmCreateTaskRequest, AgentAlgorithmCreateTaskResponse>(
    '/api/agent/algorithm-tools/create-task',
    payload,
    signal,
  )
}

function withTaskQuery(
  path: string,
  params: {
    farm_id?: string | null
    field_id?: string | null
    season_id?: string | null
    limit?: number
    offset?: number
  } = {},
) {
  const query = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === '') return
    query.set(key, String(value))
  })
  const suffix = query.toString()
  return suffix ? `${path}?${suffix}` : path
}

export function listAgentAlgorithmTasks(
  params: {
    farm_id?: string | null
    field_id?: string | null
    season_id?: string | null
    limit?: number
    offset?: number
  } = {},
  signal?: AbortSignal,
): Promise<AgentAlgorithmTaskListResponse> {
  return get<AgentAlgorithmTaskListResponse>(
    withTaskQuery('/api/agent/algorithm-tools/tasks', params),
    signal,
  )
}

export function getAgentAlgorithmTask(
  taskId: string,
  signal?: AbortSignal,
): Promise<AgentAlgorithmTaskState> {
  return get<AgentAlgorithmTaskState>(
    `/api/agent/algorithm-tools/tasks/${encodeURIComponent(taskId)}`,
    signal,
  )
}

export function getCultivationSamplingOptions(
  params: { farm_id: string; field_id: string; season_id: string },
  signal?: AbortSignal,
): Promise<CultivationSamplingOptionsResponse> {
  const query = new URLSearchParams(params)
  return get<CultivationSamplingOptionsResponse>(
    `/api/agent/algorithm-tools/cultivation/sampling-options?${query.toString()}`,
    signal,
  )
}

export function putCultivationSamplingBinding(
  fieldId: string,
  payload: CultivationSamplingBindingUpsert,
  signal?: AbortSignal,
): Promise<CultivationSamplingBindingResponse> {
  return put<CultivationSamplingBindingUpsert, CultivationSamplingBindingResponse>(
    `/api/agent/algorithm-tools/cultivation/sampling-bindings/${encodeURIComponent(fieldId)}`,
    payload,
    signal,
  )
}

export function getCultivationBatch(
  batchId: string,
  signal?: AbortSignal,
): Promise<CultivationBatchState> {
  return get<CultivationBatchState>(
    `/api/agent/algorithm-tools/cultivation/batches/${encodeURIComponent(batchId)}`,
    signal,
  )
}
