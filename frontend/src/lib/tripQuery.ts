// A trip request, and how it is written in a link. The names match the API's query
// parameters, so the same text works for the app's share links and for GET /api/v1/route-plans/.

export interface TripRequest {
  start: string
  finish: string
  /** Fuel in the tank at the start, 0 to 1. */
  startFuelFraction: number
  /** Time cost of one fuel stop in dollars; 0 = strictly cheapest fuel. */
  stopCostUsd: number
  /** Count the miles to each stop and back. */
  countDetour: boolean
}

export const DEFAULT_OPTIONS = {
  startFuelFraction: 1,
  stopCostUsd: 10,
  countDetour: false,
} as const

export function toSearchParams(trip: TripRequest): URLSearchParams {
  const params = new URLSearchParams({ start: trip.start.trim(), finish: trip.finish.trim() })
  if (trip.startFuelFraction !== DEFAULT_OPTIONS.startFuelFraction) {
    params.set('start_fuel_fraction', String(trip.startFuelFraction))
  }
  if (trip.stopCostUsd !== DEFAULT_OPTIONS.stopCostUsd) {
    params.set('stop_cost_usd', String(trip.stopCostUsd))
  }
  if (trip.countDetour !== DEFAULT_OPTIONS.countDetour) {
    params.set('count_detour', String(trip.countDetour))
  }
  return params
}

function numberParam(params: URLSearchParams, name: string, fallback: number): number {
  const raw = params.get(name)
  if (raw === null || raw.trim() === '') return fallback
  const value = Number(raw)
  return Number.isFinite(value) ? value : fallback
}

/** Reads a trip from a link. Returns null when the link has no start and finish. */
export function fromSearchParams(params: URLSearchParams): TripRequest | null {
  const start = params.get('start')?.trim()
  const finish = params.get('finish')?.trim()
  if (!start || !finish) return null
  return {
    start,
    finish,
    startFuelFraction: numberParam(
      params,
      'start_fuel_fraction',
      DEFAULT_OPTIONS.startFuelFraction,
    ),
    stopCostUsd: numberParam(params, 'stop_cost_usd', DEFAULT_OPTIONS.stopCostUsd),
    countDetour: params.get('count_detour') === 'true',
  }
}

export const EXAMPLE_TRIPS: { id: string; title: string; detail: string; trip: TripRequest }[] = [
  {
    id: 'la-ny',
    title: 'Los Angeles → New York',
    detail: 'Coast to coast, about 2,800 miles',
    trip: { start: 'Los Angeles, CA', finish: 'New York, NY', ...DEFAULT_OPTIONS },
  },
  {
    id: 'dallas-denver',
    title: 'Dallas → Denver',
    detail: 'About 880 miles, one fuel stop',
    trip: { start: 'Dallas, TX', finish: 'Denver, CO', ...DEFAULT_OPTIONS },
  },
  {
    id: 'la-vegas',
    title: 'Los Angeles → Las Vegas',
    detail: 'Under one tank: no stop needed',
    trip: { start: 'Los Angeles, CA', finish: 'Las Vegas, NV', ...DEFAULT_OPTIONS },
  },
]
