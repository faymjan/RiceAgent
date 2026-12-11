import { post } from './client'
import type { WebEvidenceSearchRequest, WebEvidenceSearchResponse } from '@/types/api'

export function searchWebEvidence(
  payload: WebEvidenceSearchRequest,
  signal?: AbortSignal,
): Promise<WebEvidenceSearchResponse> {
  return post<WebEvidenceSearchRequest, WebEvidenceSearchResponse>(
    '/api/web-evidence/search',
    payload,
    signal,
  )
}
