import type { ResultForUser } from '@/domain/result'
import type { AlgorithmRegistryResultResponse } from '@/types/algorithms'
import { hasReadableResultArtifacts, isReadableAuthorizedResult } from '@/utils/resultReadability'
import { mapTaskStatus } from './taskStatus'

export function mapResultForUser(
  taskId: string,
  taskStatus: unknown,
  response: AlgorithmRegistryResultResponse | null | undefined,
): ResultForUser {
  const execution = mapTaskStatus(taskStatus)
  const readable = isReadableAuthorizedResult(taskId, response)
  const hasArtifacts = hasReadableResultArtifacts(taskId, response)
  const numericResultAllowed = readable && response?.numeric_result_allowed === true
  const status = readable ? 'complete' : execution.status === 'failed' ? 'failed' : execution.status === 'working' ? 'working' : 'needs_attention'
  return {
    status,
    readable,
    hasArtifacts,
    numericResultAllowed,
    message: readable ? '可信结果可用于受控解释' : '当前没有匹配且已授权的真实结果',
    technicalDetail: {
      rawStatus: response?.status || execution.technicalDetail.rawStatus,
      rawReason: response?.message || execution.technicalDetail.rawReason,
      detail: { taskId, responseTaskId: response?.task_id ?? null, resultId: response?.result?.id ?? null },
    },
  }
}
