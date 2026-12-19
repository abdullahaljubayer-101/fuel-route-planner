import { toSearchParams, type TripRequest } from '../lib/tripQuery'
import type { ApiErrorBody, PlaceMatch, Plan } from './types'

export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }

  /** Worth a "Try again": the service or the network failed, not the request. */
  get retryable(): boolean {
    return this.status === 0 || this.status >= 500 || this.status === 429
  }
}

async function getJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, { headers: { Accept: 'application/json' }, signal })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'network_error', 'Could not reach the server. Check your connection.')
  }
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    const error = (body as ApiErrorBody | null)?.error
    throw new ApiError(
      response.status,
      error?.code ?? 'error',
      error?.message ?? `The server answered with an error (${response.status}).`,
    )
  }
  return body as T
}

export function fetchPlan(trip: TripRequest, signal?: AbortSignal): Promise<Plan> {
  return getJson<Plan>(`/api/v1/route-plans/?${toSearchParams(trip).toString()}`, signal)
}

export function searchPlaces(query: string, signal?: AbortSignal): Promise<PlaceMatch[]> {
  const params = new URLSearchParams({ q: query, limit: '6' })
  return getJson<PlaceMatch[]>(`/api/v1/places/?${params.toString()}`, signal)
}
