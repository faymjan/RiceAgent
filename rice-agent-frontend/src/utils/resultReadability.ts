import type {
  AlgorithmRegistryResultResponse,
  AlgorithmRegistryTask,
} from '@/types/algorithms'

const RESULT_QUERY_BLOCKED_STATUSES = new Set(['error', 'failed', 'cancelled'])
const REAL_RESULT_ID_PATTERN = /^alg_result_[a-z0-9]+$/i

export interface AuthorizedResultIdentity {
  responseTaskId: string
  resultId: string
  resultTaskId: string
}

export function isReadableAuthorizedResultIdentity(taskId: string, identity: AuthorizedResultIdentity): boolean {
  return REAL_RESULT_ID_PATTERN.test(identity.resultId)
    && identity.responseTaskId === taskId
    && identity.resultTaskId === taskId
}

export function taskCanQueryRegisteredResult(
  task: AlgorithmRegistryTask | null | undefined,
  hasRegisteredResult: boolean,
): boolean {
  return Boolean(
    task
    && hasRegisteredResult
    && !RESULT_QUERY_BLOCKED_STATUSES.has(task.status),
  )
}

export function isReadableAuthorizedResult(
  taskId: string,
  response: AlgorithmRegistryResultResponse | null | undefined,
): boolean {
  const result = response?.result
  if (!result || !response) return false
  return isReadableAuthorizedResultIdentity(taskId, {
    responseTaskId: response.task_id,
    resultId: result.id,
    resultTaskId: result.task_id,
  })
}

export function hasReadableResultArtifacts(
  taskId: string,
  response: AlgorithmRegistryResultResponse | null | undefined,
): boolean {
  return isReadableAuthorizedResult(taskId, response)
    && response!.result_files.some(file => Boolean(file.file_id && file.file_name))
}
