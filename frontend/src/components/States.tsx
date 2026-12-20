import { ApiError } from '../api/client'

export function ResultSkeleton() {
  return (
    <div className="result" aria-busy="true">
      <output className="visually-hidden">Planning the route and fuel stops…</output>
      <div className="skeleton skeleton-title" />
      <div className="stats" aria-hidden="true">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="stat">
            <div className="skeleton skeleton-label" />
            <div className="skeleton skeleton-number" />
          </div>
        ))}
      </div>
      <div className="skeleton skeleton-line" />
      <div className="skeleton skeleton-line short" />
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="skeleton-row" aria-hidden="true">
          <div className="skeleton skeleton-dot" />
          <div className="skeleton skeleton-line" />
        </div>
      ))}
    </div>
  )
}

const HELP: Record<string, string> = {
  no_fuel_plan: 'Try more fuel at the start (Advanced options), or a different start or finish.',
  outside_usa: 'Both places need to be in the United States.',
  location_not_found: 'Pick a place from the suggestions, or type it as “City, ST”.',
  same_place: 'Choose a finish somewhere else.',
  no_route: 'The router found no road between these places.',
}

export function ErrorState({ error, onRetry }: { error: Error; onRetry: () => void }) {
  const apiError = error instanceof ApiError ? error : null
  const help = apiError ? HELP[apiError.code] : 'Check your connection and try again.'
  return (
    <div className="error-state" role="alert">
      <div className="error-icon" aria-hidden="true">
        <svg viewBox="0 0 20 20" width="20" height="20">
          <circle cx="10" cy="10" r="8.25" fill="none" stroke="currentColor" strokeWidth="1.5" />
          <path d="M10 5.75v5.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
          <circle cx="10" cy="14" r="1" fill="currentColor" />
        </svg>
      </div>
      <div>
        <h2>
          {apiError?.retryable === false ? 'This trip can’t be planned' : 'Something went wrong'}
        </h2>
        <p>{error.message}</p>
        {help && <p className="help">{help}</p>}
        <button type="button" className="secondary" onClick={onRetry}>
          Try again
        </button>
      </div>
    </div>
  )
}
