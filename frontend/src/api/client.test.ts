import { describe, expect, it, vi } from 'vitest'
import { jsonResponse, makePlan } from '../test/fixtures'
import { ApiError, fetchPlan, searchPlaces } from './client'

const trip = {
  start: 'Dallas, TX',
  finish: 'Denver, CO',
  startFuelFraction: 1,
  stopCostUsd: 0,
  countDetour: false,
}

describe('API client', () => {
  it('asks for a plan with the trip as query parameters', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(makePlan()))
    const plan = await fetchPlan(trip)
    expect(plan.totals.stops).toBe(2)
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/route-plans/?start=Dallas%2C+TX&finish=Denver%2C+CO&stop_cost_usd=0',
      expect.objectContaining({ headers: { Accept: 'application/json' } }),
    )
  })

  it("turns the API's error body into an ApiError", async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      jsonResponse(
        { error: { code: 'same_place', message: 'Start and finish are the same place.' } },
        422,
      ),
    )
    const error = await fetchPlan(trip).catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 422, code: 'same_place', retryable: false })
  })

  it('treats a server failure without a body as retryable', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('<html>', { status: 502 }))
    const error = (await fetchPlan(trip).catch((e: unknown) => e)) as ApiError
    expect(error.message).toBe('The server answered with an error (502).')
    expect(error.retryable).toBe(true)
  })

  it('reports a network failure plainly', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'))
    const error = (await fetchPlan(trip).catch((e: unknown) => e)) as ApiError
    expect(error.code).toBe('network_error')
    expect(error.retryable).toBe(true)
  })

  it('passes an abort through untouched', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new DOMException('aborted', 'AbortError'))
    await expect(fetchPlan(trip)).rejects.toMatchObject({ name: 'AbortError' })
  })

  it('searches places', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse([]))
    await searchPlaces('Dal')
    expect(fetchMock.mock.calls[0]?.[0]).toBe('/api/v1/places/?q=Dal&limit=6')
  })
})
