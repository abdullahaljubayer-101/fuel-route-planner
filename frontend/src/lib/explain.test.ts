import { describe, expect, it } from 'vitest'
import { makePlan } from '../test/fixtures'
import { explainPlan } from './explain'

describe('explainPlan', () => {
  it('explains a plan with stops and the time cost', () => {
    const text = explainPlan(makePlan())
    expect(text).toContain('90 fuel stops lie within 2 miles of the route')
    expect(text).toContain('$10.00 of driver time')
    expect(text).toContain('not part of the $128.21 fuel bill')
    expect(text).toContain('$2.949 a gallon')
    expect(text).toContain('buys 43.2 gal of the 88.2 gal it burns')
  })

  it('says when the plan is the strictly cheapest', () => {
    const plan = makePlan()
    plan.assumptions.stop_cost_usd = 0
    expect(explainPlan(plan)).toContain('strictly cheapest fuel plan')
  })

  it('explains why no stop is needed', () => {
    const plan = makePlan({ fuel_stops: [] })
    plan.totals.distance_miles = 292.8
    expect(explainPlan(plan)).toBe(
      'The truck starts with 50.0 gal, enough for 500 mi, and the trip is 293 mi, so no fuel stop is needed.',
    )
  })
})
