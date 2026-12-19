import { describe, expect, it } from 'vitest'
import { DEFAULT_OPTIONS, EXAMPLE_TRIPS, fromSearchParams, toSearchParams } from './tripQuery'

describe('trip links', () => {
  it('leave out options at their default', () => {
    const params = toSearchParams({
      start: ' Dallas, TX ',
      finish: 'Denver, CO',
      ...DEFAULT_OPTIONS,
    })
    expect(params.toString()).toBe('start=Dallas%2C+TX&finish=Denver%2C+CO')
  })

  it('round-trip every option', () => {
    const trip = {
      start: 'Dallas, TX',
      finish: 'Denver, CO',
      startFuelFraction: 0.05,
      stopCostUsd: 0,
      countDetour: true,
    }
    const params = toSearchParams(trip)
    expect(params.get('stop_cost_usd')).toBe('0')
    expect(params.get('start_fuel_fraction')).toBe('0.05')
    expect(params.get('count_detour')).toBe('true')
    expect(fromSearchParams(params)).toEqual(trip)
  })

  it('need a start and a finish', () => {
    expect(fromSearchParams(new URLSearchParams('start=Dallas'))).toBeNull()
    expect(fromSearchParams(new URLSearchParams('start=&finish=Denver'))).toBeNull()
  })

  it('fall back to defaults for broken numbers', () => {
    const trip = fromSearchParams(new URLSearchParams('start=A&finish=B&stop_cost_usd=abc'))
    expect(trip?.stopCostUsd).toBe(DEFAULT_OPTIONS.stopCostUsd)
  })

  it('offer the three example trips', () => {
    expect(EXAMPLE_TRIPS.map((e) => e.trip.finish)).toEqual([
      'New York, NY',
      'Denver, CO',
      'Las Vegas, NV',
    ])
  })
})
