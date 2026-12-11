import { get, post, postForm } from './client'
import { API_BASE_URL, ApiRequestError } from './client'
import type {
  AlgorithmHealthResponse,
  AlgorithmResultFileListResponse,
  AlgorithmRegistryResultResponse,
  AlgorithmRegistryTask,
  AlgorithmRegistryTaskListParams,
  AlgorithmRegistryTaskListResponse,
  AlgorithmTaskResponse,
  CultivationPlanRequest,
  RgbFertilizerByAssetRequest,
} from '@/types/algorithms'

function isInvalidRegistryFilterValue(key: string, value: unknown): boolean {
  if (value === undefined || value === null || value === '') return true
  if (typeof value !== 'string') return false
  const trimmed = value.trim()
  if (!trimmed) return true
  if (!['farm_id', 'field_id', 'season_id', 'asset_id'].includes(key)) return false
  const lower = trimmed.toLowerCase()
  return lower.includes('_demo') || lower.startsWith('demo_')
}

export function cleanAlgorithmTaskFilters(
  params: AlgorithmRegistryTaskListParams = {},
): AlgorithmRegistryTaskListParams {
  const cleaned: AlgorithmRegistryTaskListParams = {}
  Object.entries(params).forEach(([key, value]) => {
    if (isInvalidRegistryFilterValue(key, value)) return
    cleaned[key as keyof AlgorithmRegistryTaskListParams] = value as never
  })
  return cleaned
}

function withQuery(path: string, params?: AlgorithmRegistryTaskListParams) {
  if (!params) return path
  const query = new URLSearchParams()
  Object.entries(cleanAlgorithmTaskFilters(params)).forEach(([key, value]) => {
    query.set(key, String(value))
  })
  const suffix = query.toString()
  return suffix ? `${path}?${suffix}` : path
}

export async function callCultivationPlan(
  payload: CultivationPlanRequest,
  signal?: AbortSignal,
): Promise<AlgorithmTaskResponse> {
  const body = {
    ...payload,
    plantingVariety: payload.variety_name,
    plantingMethod: payload.cultivation_method,
    actualSowingDate: payload.sowing_date,
    targetYield: payload.target_yield_kg_per_mu,
    seedPurity: payload.seed_purity,
    germinationRate: payload.germination_rate,
    emergenceRate: payload.emergence_rate,
    cultivar: {
      gw: payload.thousand_grain_weight,
    },
    options: {
      allow_non_weather_defaults: payload.allow_non_weather_defaults,
    },
  }

  return post<typeof body, AlgorithmTaskResponse>(
    '/api/algorithms/cultivation-plan',
    body,
    signal,
  )
}

export async function callRgbFertilizer(
  formData: FormData,
  signal?: AbortSignal,
): Promise<AlgorithmTaskResponse> {
  return postForm<AlgorithmTaskResponse>(
    '/api/algorithms/rgb-fertilizer',
    formData,
    signal,
  )
}

export async function callRgbFertilizerByAsset(
  payload: RgbFertilizerByAssetRequest,
  signal?: AbortSignal,
): Promise<AlgorithmTaskResponse> {
  return post<RgbFertilizerByAssetRequest, AlgorithmTaskResponse>(
    '/api/algorithms/rgb-fertilizer/by-asset',
    payload,
    signal,
  )
}

export async function getAlgorithmTaskProgress(
  algorithm: 'cultivation' | 'rgb',
  taskId: string,
  signal?: AbortSignal,
): Promise<AlgorithmTaskResponse> {
  return get<AlgorithmTaskResponse>(
    `/api/algorithms/tasks/${algorithm}/${encodeURIComponent(taskId)}`,
    signal,
  )
}

export async function getAlgorithmTaskResult(
  algorithm: 'cultivation' | 'rgb',
  taskId: string,
  signal?: AbortSignal,
): Promise<AlgorithmTaskResponse> {
  return get<AlgorithmTaskResponse>(
    `/api/algorithms/tasks/${algorithm}/${encodeURIComponent(taskId)}/result`,
    signal,
  )
}

export async function getAlgorithmHealth(signal?: AbortSignal): Promise<AlgorithmHealthResponse> {
  return get<AlgorithmHealthResponse>('/api/algorithms/health', signal)
}

export async function getExpertAlgorithmHealth(signal?: AbortSignal): Promise<AlgorithmHealthResponse> {
  return get<AlgorithmHealthResponse>('/api/agent/algorithm-tools/health', signal)
}

export async function listAlgorithmRegistryTasks(
  params: AlgorithmRegistryTaskListParams = {},
  signal?: AbortSignal,
): Promise<AlgorithmRegistryTaskListResponse> {
  return get<AlgorithmRegistryTaskListResponse>(
    withQuery('/api/algorithms/tasks', params),
    signal,
  )
}

export async function getAlgorithmRegistryTask(
  taskId: string,
  signal?: AbortSignal,
): Promise<AlgorithmRegistryTask> {
  return get<AlgorithmRegistryTask>(
    `/api/algorithms/tasks/${encodeURIComponent(taskId)}`,
    signal,
  )
}

export async function getAlgorithmRegistryTaskResult(
  taskId: string,
  signal?: AbortSignal,
): Promise<AlgorithmRegistryResultResponse> {
  return get<AlgorithmRegistryResultResponse>(
    `/api/algorithms/tasks/${encodeURIComponent(taskId)}/result`,
    signal,
  )
}

export async function listAlgorithmRegistryResultFiles(
  taskId: string,
  signal?: AbortSignal,
): Promise<AlgorithmResultFileListResponse> {
  return get<AlgorithmResultFileListResponse>(
    `/api/algorithms/tasks/${encodeURIComponent(taskId)}/result/files`,
    signal,
  )
}

export async function getSpatialArtifactDescriptor(
  taskId: string,
  fileId: string,
  signal?: AbortSignal,
): Promise<unknown> {
  return get<unknown>(
    `/api/algorithms/tasks/${encodeURIComponent(taskId)}/result/files/${encodeURIComponent(fileId)}/spatial/descriptor`,
    signal,
  )
}

export function toBackendDownloadUrl(proxyDownloadUrl: string): string {
  const apiBase = new URL(API_BASE_URL)
  const candidate = new URL(proxyDownloadUrl, `${apiBase.origin}/`)
  if (candidate.origin !== apiBase.origin || !candidate.pathname.startsWith('/api/algorithms/tasks/')) {
    throw new ApiRequestError(422, 'invalid backend proxy_download_url')
  }
  return candidate.toString()
}

export function toBackendSpatialUrl(renderUrl: string): string {
  const apiBase = new URL(API_BASE_URL)
  const candidate = new URL(renderUrl, `${apiBase.origin}/`)
  if (
    candidate.origin !== apiBase.origin ||
    !/^\/api\/algorithms\/tasks\/[^/]+\/result\/files\/[^/]+\/spatial$/.test(candidate.pathname)
  ) throw new ApiRequestError(422, 'invalid backend spatial render_url')
  return candidate.toString()
}

function readFilename(contentDisposition: string | null, fallback: string) {
  if (!contentDisposition) return fallback
  const match = contentDisposition.match(/filename="?([^";]+)"?/i)
  return match?.[1] ? decodeURIComponent(match[1]) : fallback
}

export async function downloadAlgorithmRegistryResultFile(
  proxyDownloadUrl: string,
  fallbackFileName: string,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetchAlgorithmRegistryResultFile(proxyDownloadUrl, signal)
  const blob = await response.blob()
  const filename = readFilename(response.headers.get('content-disposition'), fallbackFileName)
  const objectUrl = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = objectUrl
  link.download = filename || fallbackFileName || 'result-file'
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(objectUrl)
}

export async function fetchAlgorithmRegistryResultFile(
  proxyDownloadUrl: string,
  signal?: AbortSignal,
): Promise<Response> {
  const url = toBackendDownloadUrl(proxyDownloadUrl)
  let response: Response
  try {
    response = await fetch(url, { method: 'GET', signal, credentials: 'include' })
  } catch (err) {
    throw new ApiRequestError(0, err instanceof Error ? err.message : 'Network error')
  }

  if (!response.ok) {
    let detail = `HTTP ${response.status}`
    try {
      const errBody = await response.json() as { detail?: unknown }
      if (typeof errBody.detail === 'string') detail = errBody.detail
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiRequestError(response.status, detail)
  }

  return response
}
