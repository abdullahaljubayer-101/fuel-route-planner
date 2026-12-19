import type { Plan } from '../api/types'
import { gallons, miles, money, pricePerGallon } from './format'

/** One or two plain sentences on why the plan looks the way it does. */
export function explainPlan(plan: Plan): string {
  const { totals, assumptions, fuel_stops: stops } = plan
  const tank = assumptions.tank_range_miles
  const startFuel = assumptions.start_fuel_gallons
  const startMiles = startFuel * assumptions.miles_per_gallon
  const near = `${totals.candidate_stops} fuel ${totals.candidate_stops === 1 ? 'stop lies' : 'stops lie'} within ${assumptions.max_offroute_miles} miles of the route`

  if (stops.length === 0) {
    return `The truck starts with ${gallons(startFuel)}, enough for ${miles(startMiles)}, and the trip is ${miles(totals.distance_miles)}, so no fuel stop is needed.`
  }
  const cheapest = Math.min(...stops.map((s) => s.price_per_gallon))
  const parts = [
    `${near}. With a ${miles(tank)} tank, the plan picks the stops and amounts that make the fuel bill lowest: it fills up where fuel is cheap and buys only what it needs where fuel costs more.`,
  ]
  if (assumptions.stop_cost_usd > 0) {
    parts.push(
      `Each stop is counted as ${money(assumptions.stop_cost_usd)} of driver time, so it skips stops that would save only a few cents (that time cost is not part of the ${money(totals.fuel_cost_usd)} fuel bill).`,
    )
  } else {
    parts.push('Stops are not given a time cost, so this is the strictly cheapest fuel plan.')
  }
  parts.push(
    `The lowest price on this plan is ${pricePerGallon(cheapest)} a gallon. The truck starts with ${gallons(startFuel)}, so it buys ${gallons(totals.gallons_purchased)} of the ${gallons(totals.gallons_used)} it burns.`,
  )
  return parts.join(' ')
}
