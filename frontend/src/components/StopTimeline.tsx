import type { Plan } from '../api/types'
import { gallons, miles, money, pricePerGallon } from '../lib/format'

interface Props {
  plan: Plan
  activeStop: number | null
  onActiveStopChange: (sequence: number | null) => void
  /** Click or Enter on a stop: show it on the map. */
  onSelectStop: (sequence: number) => void
}

/** Start, every fuel stop in order, finish. Hover or focus a stop to find it on the map. */
export function StopTimeline({ plan, activeStop, onActiveStopChange, onSelectStop }: Props) {
  const stops = plan.fuel_stops
  return (
    <section className="timeline" aria-labelledby="timeline-title">
      <h3 id="timeline-title" className="section-title">
        {stops.length === 0 ? 'No fuel stop needed' : `Fuel stops (${stops.length})`}
      </h3>
      <ol>
        <li className="endpoint">
          <span className="marker start" aria-hidden="true">
            A
          </span>
          <span className="stop-main">
            <span className="stop-name">{plan.start.label}</span>
            <span className="stop-sub">Start · mile 0</span>
          </span>
        </li>
        {stops.map((stop) => (
          <li key={stop.sequence} className={stop.sequence === activeStop ? 'stop active' : 'stop'}>
            <button
              type="button"
              className="stop-row"
              onMouseEnter={() => onActiveStopChange(stop.sequence)}
              onMouseLeave={() => onActiveStopChange(null)}
              onFocus={() => onActiveStopChange(stop.sequence)}
              onBlur={() => onActiveStopChange(null)}
              onClick={() => onSelectStop(stop.sequence)}
            >
              <span className="marker" aria-hidden="true">
                {stop.sequence}
              </span>
              <span className="stop-main">
                <span className="stop-name">
                  <span className="visually-hidden">Stop {stop.sequence}: </span>
                  {stop.name}
                </span>
                <span className="stop-sub">
                  {stop.city}, {stop.state} · mile {miles(stop.route_mile).replace(' mi', '')}
                </span>
              </span>
              <span className="stop-numbers">
                <span className="stop-cost">{money(stop.cost_usd)}</span>
                <span className="stop-sub">
                  {gallons(stop.gallons)} at {pricePerGallon(stop.price_per_gallon)}
                </span>
              </span>
            </button>
          </li>
        ))}
        <li className="endpoint">
          <span className="marker finish" aria-hidden="true">
            B
          </span>
          <span className="stop-main">
            <span className="stop-name">{plan.finish.label}</span>
            <span className="stop-sub">Finish · {miles(plan.totals.distance_miles)}</span>
          </span>
        </li>
      </ol>
    </section>
  )
}
