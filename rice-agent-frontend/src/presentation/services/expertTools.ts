import { get } from '@/api/client'
import { qualifySubmission, submitAlgorithm } from '@/api/submissions'
import { getExpertAlgorithmHealth } from '@/api/algorithms'
import {
  createAgentAlgorithmTask,
  getCultivationBatch,
  getCultivationSamplingOptions,
  putCultivationSamplingBinding,
  recommendAgentAlgorithmTool,
} from '@/api/agentAlgorithmTools'
import type { ExpertCreateTaskPayload } from '@/adapters/expert'
import type { ExpertRegistryMetadata } from '@/domain/expert'
import type { AgentAlgorithmRecommendRequest } from '@/types/agentAlgorithmTools'

export function getExpertRegistryMetadata(algorithmKey: string, signal?: AbortSignal) {
  return get<ExpertRegistryMetadata>(`/api/algorithm-registry/${encodeURIComponent(algorithmKey)}`, signal)
}

export const expertToolServices = {
  qualifySubmission,
  submitAlgorithm,
  getHealth: getExpertAlgorithmHealth,
  getMetadata: getExpertRegistryMetadata,
  recommend: (payload: AgentAlgorithmRecommendRequest, signal?: AbortSignal) => recommendAgentAlgorithmTool(payload, signal),
  createTask: (payload: ExpertCreateTaskPayload, signal?: AbortSignal) => createAgentAlgorithmTask(payload, signal),
  getCultivationSamplingOptions,
  putCultivationSamplingBinding,
  getCultivationBatch,
}

export type ExpertToolServices = typeof expertToolServices
