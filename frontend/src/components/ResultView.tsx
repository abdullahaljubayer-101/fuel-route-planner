import type { Plan } from '../api/types'
import { explainPlan } from '../lib/explain'
import { duration, money, miles } from '../lib/format'
import { ShareButton } from './ShareButton'
import { StopTimeline } from './StopTimeline'

interface Props {
  plan: Plan
  shareUrl: string
  activeStop: number | null
  onActiveStopChange: (sequence: number | null) => void
  onSelectStop: (sequence: number) => void
}

const wholeGallons = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 })

export function ResultView({
  plan,
  shareUrl,
  activeStop,
  onActiveStopChange,
  onSelectStop,
}: Props) {
  const { totals, route } = plan
  const calls = plan.meta.external_calls.total ?? 0
  return (
    <section className="result" aria-labelledby="result-title">
      <h2 id="result-title" className="result-title">
        {plan.start.label} <span className="to">to</span> {plan.finish.label}
      </h2>

      <dl className="stats">
        <div className="stat">
          <dt>Fuel cost</dt>
          <dd>{money(totals.fuel_cost_usd)}</dd>
        </div>
        <div className="stat">
          <dt>Distance</dt>
          <dd>{miles(totals.distance_miles)}</dd>
          <span className="stat-sub">{duration(route.duration_hours)} driving</span>
        </div>
        <div className="stat">
          <dt>Fuel stops</dt>
          <dd>{totals.stops}</dd>
        </div>
        <div className="stat">
          <dt>Gallons bought</dt>
          <dd>{wholeGallons.format(totals.gallons_purchased)}</dd>
          <span className="stat-sub">of {wholeGallons.format(totals.gallons_used)} used</span>
        </div>
      </dl>

      <p className="explain">{explainPlan(plan)}</p>

      <StopTimeline
        plan={plan}
        activeStop={activeStop}
        onActiveStopChange={onActiveStopChange}
        onSelectStop={onSelectStop}
      />

      <div className="actions">
        <ShareButton url={shareUrl} />
        <a className="button secondary" href={plan.map_url} target="_blank" rel="noreferrer">
          Plain map page
        </a>
      </div>

      <p className="meta">
        Route by {route.provider === 'valhalla' ? 'Valhalla (truck)' : 'OSRM (car)'} · planned in{' '}
        {Math.round(plan.meta.timings_ms.total_ms ?? 0)} ms ·{' '}
        {calls === 0
          ? 'no outside call (route cached)'
          : `${calls} outside call${calls > 1 ? 's' : ''}`}{' '}
        · {totals.candidate_stops} stops checked near the route
      </p>
    </section>
  )
}
