import { useCallback, useEffect, useState } from 'react'
import { fetchPlan } from './api/client'
import type { Plan } from './api/types'
import { Intro } from './components/Intro'
import { ResultsPanel } from './components/Results'
import { RouteMap } from './components/RouteMap'
import { ErrorPanel, MapSkeleton, PanelSkeleton } from './components/StatusPanels'
import { TripForm } from './components/TripForm'
import { fromSearchParams, toSearchParams, type TripRequest } from './lib/tripQuery'

type State =
  | { status: 'idle' }
  | { status: 'loading'; trip: TripRequest }
  | { status: 'error'; trip: TripRequest; error: Error }
  | { status: 'done'; trip: TripRequest; plan: Plan }

function tripFromLocation(): TripRequest | null {
  return fromSearchParams(new URLSearchParams(window.location.search))
}

function stateFor(trip: TripRequest | null): State {
  return trip ? { status: 'loading', trip } : { status: 'idle' }
}

export default function App() {
  const [state, setState] = useState<State>(() => stateFor(tripFromLocation()))
  const [activeStop, setActiveStop] = useState<number | null>(null)
  const trip = state.status === 'idle' ? null : state.trip

  // Fetch whenever a trip starts loading; a newer trip cancels the older request.
  useEffect(() => {
    if (state.status !== 'loading') return
    const controller = new AbortController()
    const { trip: loading } = state
    fetchPlan(loading, controller.signal)
      .then((plan) => setState({ status: 'done', trip: loading, plan }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        const err = error instanceof Error ? error : new Error('Something went wrong.')
        setState({ status: 'error', trip: loading, error: err })
      })
    return () => controller.abort()
  }, [state])

  // Back and forward buttons move between plans.
  useEffect(() => {
    const onPop = () => setState(stateFor(tripFromLocation()))
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  useEffect(() => {
    document.title =
      state.status === 'done'
        ? `${state.plan.start.label} to ${state.plan.finish.label} · Fuel Route Planner`
        : 'Fuel Route Planner'
  }, [state])

  const plan = useCallback((next: TripRequest) => {
    const url = `${window.location.pathname}?${toSearchParams(next).toString()}`
    window.history.pushState(null, '', url)
    setActiveStop(null)
    setState({ status: 'loading', trip: next })
  }, [])

  const goHome = useCallback(() => {
    window.history.pushState(null, '', window.location.pathname)
    setState({ status: 'idle' })
  }, [])

  const shareUrl = trip
    ? `${window.location.origin}${window.location.pathname}?${toSearchParams(trip).toString()}`
    : window.location.href

  return (
    <div className={`app ${state.status}`}>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="topbar">
        <button type="button" className="brand" onClick={goHome}>
          <img src="/favicon.svg" alt="" width="28" height="28" />
          <span>Fuel Route Planner</span>
        </button>
        <nav aria-label="Links">
          <a href="/api/docs/">API docs</a>
        </nav>
      </header>

      <div className="layout" id="main">
        <aside className="sidebar">
          <TripForm
            key={trip ? toSearchParams(trip).toString() : 'empty'}
            initial={trip ?? undefined}
            busy={state.status === 'loading'}
            onSubmit={plan}
          />
          {state.status === 'loading' && <PanelSkeleton />}
          {state.status === 'error' && (
            <ErrorPanel error={state.error} onRetry={() => plan(state.trip)} />
          )}
          {state.status === 'done' && (
            <ResultsPanel
              plan={state.plan}
              shareUrl={shareUrl}
              activeStop={activeStop}
              onActiveStopChange={setActiveStop}
            />
          )}
        </aside>

        <main className="stage">
          {state.status === 'idle' && <Intro onExample={plan} busy={false} />}
          {state.status === 'loading' && <MapSkeleton />}
          {state.status === 'error' && <Intro onExample={plan} busy={false} />}
          {state.status === 'done' && (
            <RouteMap
              plan={state.plan}
              activeStop={activeStop}
              onActiveStopChange={setActiveStop}
            />
          )}
        </main>
      </div>

      <footer className="footer">
        <p>
          Fuel prices: the truck-stop list from the assignment. Routes: Valhalla (FOSSGIS) and OSRM.
          Places: US Census Gazetteer. Map data © OpenStreetMap contributors.
        </p>
      </footer>
    </div>
  )
}
