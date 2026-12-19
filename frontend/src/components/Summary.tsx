import type { Plan } from '../api/types'
import { duration, gallons, miles, money } from '../lib/format'

export function Summary({ plan }: { plan: Plan }) {
  const { totals, route } = plan
  const stats = [
    { label: 'Fuel cost', value: money(totals.fuel_cost_usd), accent: true },
    { label: 'Distance', value: miles(totals.distance_miles) },
    { label: 'Driving time', value: duration(route.duration_hours) },
    { label: 'Fuel stops', value: String(totals.stops) },
  ]
  return (
    <section aria-label="Trip summary">
      <dl className="stats">
        {stats.map((stat) => (
          <div key={stat.label} className={stat.accent ? 'stat accent' : 'stat'}>
            <dt>{stat.label}</dt>
            <dd>{stat.value}</dd>
          </div>
        ))}
      </dl>
      <div className="fuel-bar">
        <div className="fuel-bar-labels">
          <span>
            Used <strong>{gallons(totals.gallons_used)}</strong>
          </span>
          <span>
            Bought <strong>{gallons(totals.gallons_purchased)}</strong>
          </span>
        </div>
        <div className="fuel-bar-track" aria-hidden="true">
          <div
            className="fuel-bar-fill"
            style={{
              width: `${totals.gallons_used > 0 ? (100 * totals.gallons_purchased) / totals.gallons_used : 0}%`,
            }}
          />
        </div>
        <p className="help">
          The rest came from the fuel already in the tank at the start. Route by{' '}
          {route.provider === 'osrm' ? 'OSRM (car profile)' : 'Valhalla (truck profile)'}.
        </p>
      </div>
    </section>
  )
}
