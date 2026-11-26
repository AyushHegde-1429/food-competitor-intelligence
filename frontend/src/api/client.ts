import { API_BASE_URL } from '../config'

export class ApiError extends Error {
  status: number
  detail: string

  constructor(status: number, detail: string) {
    super(detail)
    this.status = status
    this.detail = detail
    this.name = 'ApiError'
  }
}

export async function apiGet<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`)
  if (!response.ok) throw await apiErrorFrom(response)
  return response.json() as Promise<T>
}

export async function apiPost<T, TBody>(
  path: string,
  body: TBody,
  options: { signal?: AbortSignal } = {},
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal: options.signal,
  })
  if (!response.ok) throw await apiErrorFrom(response)
  return response.json() as Promise<T>
}

async function apiErrorFrom(response: Response): Promise<ApiError> {
  let detail = `Request failed (${response.status})`
  try {
    const body = await response.json() as { detail?: unknown }
    if (typeof body.detail === 'string') detail = body.detail
  } catch {
    // Keep the HTTP-status fallback when the response has no JSON detail.
  }
  return new ApiError(response.status, detail)
}
