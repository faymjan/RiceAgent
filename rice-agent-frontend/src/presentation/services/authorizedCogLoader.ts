export interface AuthorizedCogLoadAudit {
  requestCount: number
  activeRequests: number
  simultaneousActiveMax: number
  fullFileResponseCount: number
  abortedRequestCount: number
}

export function createCogLoadAudit(): AuthorizedCogLoadAudit {
  return { requestCount: 0, activeRequests: 0, simultaneousActiveMax: 0, fullFileResponseCount: 0, abortedRequestCount: 0 }
}

export function createAuthorizedCogLoader(
  authorizedUrl: string,
  parentSignal: AbortSignal,
  audit: AuthorizedCogLoadAudit,
  fetcher: typeof fetch = fetch,
) {
  return async (requestedUrl: string, headers?: HeadersInit, requestSignal?: AbortSignal): Promise<Response> => {
    if (requestedUrl !== authorizedUrl) throw new Error('Spatial transport identity changed')
    const controller = new AbortController()
    const abort = () => controller.abort()
    parentSignal.addEventListener('abort', abort, { once: true })
    requestSignal?.addEventListener('abort', abort, { once: true })
    audit.requestCount += 1
    audit.activeRequests += 1
    audit.simultaneousActiveMax = Math.max(audit.simultaneousActiveMax, audit.activeRequests)
    try {
      const response = await fetcher(authorizedUrl, { method: 'GET', headers, credentials: 'include', signal: controller.signal })
      const rangeRequested = new Headers(headers).has('range')
      if (rangeRequested && response.status !== 206) {
        audit.fullFileResponseCount += 1
        try { await response.body?.cancel() } catch { /* no-op */ }
        throw new Error('Authorized range endpoint returned a full-file response')
      }
      if (!response.ok) throw new Error(`Authorized range request failed (${response.status})`)
      return response
    } catch (cause) {
      if (controller.signal.aborted) audit.abortedRequestCount += 1
      throw cause
    } finally {
      parentSignal.removeEventListener('abort', abort)
      requestSignal?.removeEventListener('abort', abort)
      audit.activeRequests -= 1
    }
  }
}
