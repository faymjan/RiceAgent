import type { ApiError } from '@/types/api'

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? 'http://127.0.0.1:8000'

export class ApiRequestError extends Error {
  constructor(
    public readonly status: number,
    public readonly detail: string,
  ) {
    super(`API ${status}: ${detail}`)
    this.name = 'ApiRequestError'
    if (status === 401 && typeof window !== 'undefined') {
      window.dispatchEvent(new CustomEvent('rice-agent:authentication-required'))
    }
  }
}

export async function post<TBody, TResponse>(
  path: string,
  body: TBody,
  signal?: AbortSignal,
): Promise<TResponse> {
  const url = `${API_BASE_URL}${path}`

  let response: Response
  try {
    response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      credentials: 'include',
      signal,
    })
  } catch (err) {
    // Network-level failure (backend unreachable, CORS preflight, etc.)
    throw new ApiRequestError(0, err instanceof Error ? err.message : 'Network error')
  }

  if (!response.ok) {
    let detail = `HTTP ${response.status}`
    try {
      const errBody = (await response.json()) as ApiError
      if (typeof errBody.detail === 'string') {
        detail = errBody.detail
      } else if (Array.isArray(errBody.detail)) {
        detail = errBody.detail.map((d) => d.msg).join('; ')
      }
    } catch {
      // ignore JSON parse failure on error body
    }
    throw new ApiRequestError(response.status, detail)
  }

  return response.json() as Promise<TResponse>
}

export async function patch<TBody, TResponse>(
  path: string,
  body: TBody,
  signal?: AbortSignal,
): Promise<TResponse> {
  const url = `${API_BASE_URL}${path}`

  let response: Response
  try {
    response = await fetch(url, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      credentials: 'include',
      signal,
    })
  } catch (err) {
    throw new ApiRequestError(0, err instanceof Error ? err.message : 'Network error')
  }

  if (!response.ok) {
    let detail = `HTTP ${response.status}`
    try {
      const errBody = (await response.json()) as ApiError
      if (typeof errBody.detail === 'string') {
        detail = errBody.detail
      } else if (Array.isArray(errBody.detail)) {
        detail = errBody.detail.map((d) => d.msg).join('; ')
      }
    } catch {
      // ignore JSON parse failure on error body
    }
    throw new ApiRequestError(response.status, detail)
  }

  return response.json() as Promise<TResponse>
}

export async function put<TBody, TResponse>(
  path: string,
  body: TBody,
  signal?: AbortSignal,
): Promise<TResponse> {
  const url = `${API_BASE_URL}${path}`

  let response: Response
  try {
    response = await fetch(url, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      credentials: 'include',
      signal,
    })
  } catch (err) {
    throw new ApiRequestError(0, err instanceof Error ? err.message : 'Network error')
  }

  if (!response.ok) {
    let detail = `HTTP ${response.status}`
    try {
      const errBody = (await response.json()) as ApiError
      if (typeof errBody.detail === 'string') {
        detail = errBody.detail
      } else if (Array.isArray(errBody.detail)) {
        detail = errBody.detail.map((d) => d.msg).join('; ')
      }
    } catch {
      // ignore JSON parse failure on error body
    }
    throw new ApiRequestError(response.status, detail)
  }

  return response.json() as Promise<TResponse>
}

export async function postForm<TResponse>(
  path: string,
  body: FormData,
  signal?: AbortSignal,
): Promise<TResponse> {
  const url = `${API_BASE_URL}${path}`

  let response: Response
  try {
    response = await fetch(url, {
      method: 'POST',
      headers: {},
      body,
      credentials: 'include',
      signal,
    })
  } catch (err) {
    throw new ApiRequestError(0, err instanceof Error ? err.message : 'Network error')
  }

  if (!response.ok) {
    let detail = `HTTP ${response.status}`
    try {
      const errBody = (await response.json()) as ApiError
      if (typeof errBody.detail === 'string') {
        detail = errBody.detail
      } else if (Array.isArray(errBody.detail)) {
        detail = errBody.detail.map((d) => d.msg).join('; ')
      }
    } catch {
      // ignore JSON parse failure on error body
    }
    throw new ApiRequestError(response.status, detail)
  }

  return response.json() as Promise<TResponse>
}

export async function get<TResponse>(
  path: string,
  signal?: AbortSignal,
): Promise<TResponse> {
  const url = `${API_BASE_URL}${path}`

  let response: Response
  try {
    response = await fetch(url, { method: 'GET', signal, credentials: 'include' })
  } catch (err) {
    throw new ApiRequestError(0, err instanceof Error ? err.message : 'Network error')
  }

  if (!response.ok) {
    let detail = `HTTP ${response.status}`
    try {
      const errBody = (await response.json()) as ApiError
      if (typeof errBody.detail === 'string') {
        detail = errBody.detail
      } else if (Array.isArray(errBody.detail)) {
        detail = errBody.detail.map((d) => d.msg).join('; ')
      }
    } catch {
      // ignore JSON parse failure on error body
    }
    throw new ApiRequestError(response.status, detail)
  }

  return response.json() as Promise<TResponse>
}

export async function del(path: string, signal?: AbortSignal): Promise<void> {
  const url = `${API_BASE_URL}${path}`

  let response: Response
  try {
    response = await fetch(url, { method: 'DELETE', signal, credentials: 'include' })
  } catch (err) {
    throw new ApiRequestError(0, err instanceof Error ? err.message : 'Network error')
  }

  if (!response.ok) {
    let detail = `HTTP ${response.status}`
    try {
      const errBody = (await response.json()) as ApiError
      if (typeof errBody.detail === 'string') {
        detail = errBody.detail
      } else if (Array.isArray(errBody.detail)) {
        detail = errBody.detail.map((d) => d.msg).join('; ')
      }
    } catch {
      // ignore JSON parse failure on error body
    }
    throw new ApiRequestError(response.status, detail)
  }
}
