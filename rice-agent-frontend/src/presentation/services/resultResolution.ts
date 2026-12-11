import { ApiRequestError } from '@/api/client'
import {
  getAlgorithmRegistryTask,
  getAlgorithmRegistryTaskResult,
  listAlgorithmRegistryTasks,
} from '@/api/algorithms'
import type { AlgorithmRegistryResultResponse, AlgorithmRegistryTask, AlgorithmRegistryTaskListResponse } from '@/types/algorithms'
import { isReadableAuthorizedResult, taskCanQueryRegisteredResult } from '@/utils/resultReadability'

export const RESULT_LIST_PAGE_SIZE = 10
export const RESULT_RESOLVER_MAX_PAGES = 3
// One scoped task page, at most ten authorized result lookups, plus one scoped label catalog.
export const RESULT_LIST_MAX_REQUESTS_PER_PAGE = RESULT_LIST_PAGE_SIZE + 2
const REAL_RESULT_ID_PATTERN = /^alg_result_[a-z0-9]+$/i

export interface ResultResolutionServices {
  listTasks: typeof listAlgorithmRegistryTasks
  getTask: typeof getAlgorithmRegistryTask
  getResult: typeof getAlgorithmRegistryTaskResult
}

export interface AuthorizedResolvedResult {
  task: AlgorithmRegistryTask
  response: AlgorithmRegistryResultResponse
}

export interface AuthorizedResultsPage {
  candidates: AlgorithmRegistryTask[]
  resolved: AuthorizedResolvedResult[]
  totalTasks: number
  page: number
  pageSize: number
  requestCount: number
}

export interface AuthorizedFieldResults {
  resolved: AuthorizedResolvedResult[]
  requestCount: number
}

const defaultServices: ResultResolutionServices = {
  listTasks: listAlgorithmRegistryTasks,
  getTask: getAlgorithmRegistryTask,
  getResult: getAlgorithmRegistryTaskResult,
}

function isResultCandidateTask(task: AlgorithmRegistryTask & { has_result?: boolean }) {
  const diagnostic = `${task.integration_status || ''} ${task.blocker_code || ''} ${task.error_message || ''}`
  return taskCanQueryRegisteredResult(task, Boolean(task.has_result))
    && !/(?:NOT_ELIGIBLE|BAND_MAPPING_UNRESOLVED)/i.test(diagnostic)
}

async function resolveCandidates(
  tasks: AlgorithmRegistryTask[],
  services: ResultResolutionServices,
  signal?: AbortSignal,
) {
  const settled = await Promise.allSettled(tasks.map(async task => ({ task, response: await services.getResult(task.task_id, signal) })))
  const resolved: AuthorizedResolvedResult[] = []
  for (const item of settled) {
    if (item.status === 'rejected') {
      if (item.reason instanceof Error && item.reason.name === 'AbortError') throw item.reason
      if (item.reason instanceof ApiRequestError && item.reason.status === 403) throw item.reason
      continue
    }
    if (isReadableAuthorizedResult(item.value.task.task_id, item.value.response)) resolved.push(item.value)
  }
  return resolved
}

export async function resolveAuthorizedResultsPage(
  page: number,
  signal?: AbortSignal,
  services: ResultResolutionServices = defaultServices,
): Promise<AuthorizedResultsPage> {
  const safePage = Math.max(1, Math.trunc(page) || 1)
  const list = await services.listTasks({ limit: RESULT_LIST_PAGE_SIZE, offset: (safePage - 1) * RESULT_LIST_PAGE_SIZE }, signal)
  const candidates = list.items.filter(isResultCandidateTask)
  const resolved = await resolveCandidates(candidates, services, signal)
  return { candidates, resolved, totalTasks: list.total, page: safePage, pageSize: list.limit, requestCount: 1 + candidates.length }
}

export async function resolveAuthorizedResultsForField(
  fieldId: string,
  signal?: AbortSignal,
  services: ResultResolutionServices = defaultServices,
): Promise<AuthorizedFieldResults> {
  if (!fieldId) return { resolved: [], requestCount: 0 }
  const list = await services.listTasks({ field_id: fieldId, limit: RESULT_LIST_PAGE_SIZE, offset: 0 }, signal)
  const candidates = list.items.filter(task => task.field_id === fieldId && isResultCandidateTask(task))
  const resolved = await resolveCandidates(candidates, services, signal)
  return { resolved, requestCount: 1 + candidates.length }
}

export async function resolveAuthorizedResultById(
  resultId: string,
  signal?: AbortSignal,
  services: ResultResolutionServices = defaultServices,
): Promise<AuthorizedResolvedResult | null> {
  if (!REAL_RESULT_ID_PATTERN.test(resultId)) return null
  for (let page = 1; page <= RESULT_RESOLVER_MAX_PAGES; page += 1) {
    const list: AlgorithmRegistryTaskListResponse = await services.listTasks({ limit: RESULT_LIST_PAGE_SIZE, offset: (page - 1) * RESULT_LIST_PAGE_SIZE }, signal)
    const resolved = await resolveCandidates(list.items.filter(isResultCandidateTask), services, signal)
    const match = resolved.find(item => item.response.result?.id === resultId)
    if (match) {
      const task = await services.getTask(match.task.task_id, signal)
      const response = await services.getResult(task.task_id, signal)
      if (!isReadableAuthorizedResult(task.task_id, response) || response.result?.id !== resultId) return null
      return { task, response }
    }
    if (list.offset + list.items.length >= list.total) break
  }
  return null
}
