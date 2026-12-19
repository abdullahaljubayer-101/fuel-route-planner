import type { Plan } from '../api/types'
import { explainPlan } from '../lib/explain'
import { ShareButton } from './ShareButton'
import { StopsTable } from './StopsTable'
import { Summary } from './Summary'

interface Props {
  plan: Plan
  shareUrl: string
  activeStop: number | null
  onActiveStopChange: (sequence: number | null) => void
}

export function ResultsPanel({ plan, shareUrl, activeStop, onActiveStopChange }: Props) {
  const calls = plan.meta.external_calls.total ?? 0
  return (
    <section className="results-panel" aria-labelledby="result-title" aria-live="polite">
      <h2 id="result-title">
        {plan.start.label} <span className="to">to</span> {plan.finish.label}
      </h2>
      <Summary plan={plan} />
      <p className="explain">{explainPlan(plan)}</p>
      <StopsTable
        stops={plan.fuel_stops}
        activeStop={activeStop}
        onActiveStopChange={onActiveStopChange}
      />
      <div className="result-actions">
        <ShareButton url={shareUrl} />
        <a className="link" href={plan.map_url} target="_blank" rel="noreferrer">
          Open the plain map page
        </a>
      </div>
      <p className="meta-line">
        Planned in {Math.round(plan.meta.timings_ms.total_ms ?? 0)} ms ·{' '}
        {calls === 0
          ? 'no outside call (route cached)'
          : `${calls} outside call${calls > 1 ? 's' : ''}`}{' '}
        · {plan.totals.candidate_stops} stops checked near the route
      </p>
    </section>
  )
}
