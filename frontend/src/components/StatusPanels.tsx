import { ApiError } from '../api/client'

export function PanelSkeleton() {
  return (
    <div className="results-panel" aria-busy="true">
      <output className="visually-hidden">Planning the route and fuel stops…</output>
      <div className="skeleton title" />
      <div className="stats">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="skeleton stat-box" />
        ))}
      </div>
      <div className="skeleton line" />
      <div className="skeleton line short" />
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="skeleton row" />
      ))}
    </div>
  )
}

export function MapSkeleton() {
  return <div className="skeleton map" aria-hidden="true" />
}

const HELP: Record<string, string> = {
  no_fuel_plan: 'Try more fuel at the start (Advanced), or a different start or finish.',
  outside_usa: 'Both places must be in the United States.',
  location_not_found: 'Pick a place from the suggestions, or use “City, ST”.',
  same_place: 'Choose a finish that is somewhere else.',
  no_route: 'The router found no road between these places.',
}

export function ErrorPanel({ error, onRetry }: { error: Error; onRetry: () => void }) {
  const apiError = error instanceof ApiError ? error : null
  const help = apiError ? HELP[apiError.code] : undefined
  return (
    <div className="error-panel card" role="alert">
      <h2>
        {apiError?.retryable === false ? 'This trip can’t be planned' : 'Something went wrong'}
      </h2>
      <p>{error.message}</p>
      {help && <p className="help">{help}</p>}
      <button type="button" className="primary" onClick={onRetry}>
        Try again
      </button>
    </div>
  )
}
