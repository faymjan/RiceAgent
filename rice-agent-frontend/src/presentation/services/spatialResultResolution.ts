import { ApiRequestError } from '@/api/client'
import { getSpatialArtifactDescriptor } from '@/api/algorithms'
import { mapSpatialFallback, mapSpatialWorkspace } from '@/adapters/spatial'
import type { SpatialResultType, SpatialWorkspacePresentation } from '@/domain/spatial'
import type { AlgorithmResultFileRecord } from '@/types/algorithms'

export interface SpatialResolutionServices {
  getDescriptor(taskId: string, fileId: string, signal?: AbortSignal): Promise<unknown>
}

const defaultServices: SpatialResolutionServices = { getDescriptor: getSpatialArtifactDescriptor }

export async function resolveSpatialResultWorkspace(
  taskId: string,
  resultId: string,
  resultType: SpatialResultType,
  files: AlgorithmResultFileRecord[],
  signal: AbortSignal,
  services: SpatialResolutionServices = defaultServices,
): Promise<SpatialWorkspacePresentation | null> {
  if (resultType === 'none') return null
  const downloadable = files.some(file => Boolean(file.proxy_download_url) && String(file.availability || file.status).toLowerCase() !== 'unavailable')
  const descriptors: unknown[] = []
  for (const file of files) {
    if (signal.aborted) throw new DOMException('Aborted', 'AbortError')
    try {
      const descriptor = await services.getDescriptor(taskId, file.file_id, signal)
      const raw = descriptor && typeof descriptor === 'object' ? descriptor as Record<string, unknown> : null
      if (raw?.result_id !== resultId || raw?.artifact_id !== file.file_id) continue
      descriptors.push(descriptor)
    } catch (cause) {
      if (cause instanceof Error && cause.name === 'AbortError') throw cause
      if (cause instanceof ApiRequestError && cause.status === 403) {
        return { resultType, artifact: null, fallback: mapSpatialFallback('ARTIFACT_UNAUTHORIZED', false), diagnostics: [] }
      }
      if (cause instanceof ApiRequestError && cause.status === 404) continue
      throw cause
    }
  }
  return mapSpatialWorkspace(resultType, descriptors, downloadable)
}
