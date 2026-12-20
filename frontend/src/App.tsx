import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from 'react'
import { fetchPlan } from './api/client'
import type { Plan } from './api/types'
import { ExampleChips } from './components/ExampleChips'
import { ResultView } from './components/ResultView'
import { ErrorState, ResultSkeleton } from './components/States'
import { TripForm } from './components/TripForm'
import { money } from './lib/format'
import type { MapPadding } from './lib/mapStyles'
import { fromSearchParams, toSearchParams, type TripRequest } from './lib/tripQuery'
import { DARK, MOBILE, REDUCED_MOTION, useMediaQuery } from './lib/useMediaQuery'

// The map library is large; the panel shows first and the map loads beside it.
const MapView = lazy(() => import('./components/MapView'))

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

const PANEL_WIDTH = 400
const GAP = 16

export default function App() {
  const [state, setState] = useState<State>(() => stateFor(tripFromLocation()))
  const [activeStop, setActiveStop] = useState<number | null>(null)
  const [sheetOpen, setSheetOpen] = useState(true)
  const [focus, setFocus] = useState<{ sequence: number; key: number } | null>(null)
  // With a plan on screen the form folds into one line; Edit trip opens it again.
  const [editing, setEditing] = useState(false)
  const [focusForm, setFocusForm] = useState(false)
  const dark = useMediaQuery(DARK)
  const mobile = useMediaQuery(MOBILE)
  const reducedMotion = useMediaQuery(REDUCED_MOTION)
  const trip = state.status === 'idle' ? null : state.trip

  // Fetch whenever a trip starts loading; a newer trip cancels the older request.
  useEffect(() => {
    if (state.status !== 'loading') return
    const controller = new AbortController()
    const { trip: loading } = state
    fetchPlan(loading, controller.signal)
      .then((plan) => {
        setState({ status: 'done', trip: loading, plan })
        // On a phone, the sheet drops to half height so the route shows above it.
        if (window.matchMedia(MOBILE).matches) setSheetOpen(false)
      })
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
    setEditing(false)
    setFocusForm(false)
    setState({ status: 'loading', trip: next })
  }, [])

  const goHome = useCallback(() => {
    window.history.pushState(null, '', window.location.pathname)
    setSheetOpen(true)
    setEditing(false)
    setState({ status: 'idle' })
  }, [])

  const showForm = state.status === 'idle' || state.status === 'error' || editing

  // "/" opens the folded form and puts the cursor in Start (the form handles it when open).
  useEffect(() => {
    if (showForm) return
    function onKey(event: KeyboardEvent) {
      if (event.key !== '/' || event.metaKey || event.ctrlKey || event.altKey) return
      if (event.target instanceof HTMLInputElement) return
      event.preventDefault()
      setSheetOpen(true)
      setFocusForm(true)
      setEditing(true)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [showForm])

  const padding = useMemo<MapPadding>(
    () =>
      mobile
        ? { top: 56, right: 28, bottom: Math.round(window.innerHeight * 0.45) + 16, left: 28 }
        : { top: 56, right: 72, bottom: 56, left: PANEL_WIDTH + GAP * 2 + 40 },
    [mobile],
  )

  const shareUrl = trip
    ? `${window.location.origin}${window.location.pathname}?${toSearchParams(trip).toString()}`
    : window.location.href

  return (
    <div className="app">
      <a className="skip-link" href="#panel">
        Skip to the trip form
      </a>

      <Suspense fallback={<div className="map map-loading" />}>
        <MapView
          plan={state.status === 'done' ? state.plan : null}
          scheme={dark ? 'dark' : 'light'}
          padding={padding}
          reducedMotion={reducedMotion}
          activeStop={activeStop}
          onActiveStopChange={setActiveStop}
          focus={focus}
        />
      </Suspense>

      <aside
        id="panel"
        className={`panel ${sheetOpen ? 'open' : 'collapsed'}`}
        aria-label="Trip planner"
      >
        <button
          type="button"
          className="sheet-handle"
          aria-expanded={sheetOpen}
          aria-controls="panel-body"
          onClick={() => setSheetOpen((open) => !open)}
        >
          <span className="visually-hidden">
            {sheetOpen ? 'Show more map' : 'Show the details'}
          </span>
        </button>

        <div id="panel-body" className="panel-body">
          <header className="panel-header">
            <button type="button" className="brand" onClick={goHome}>
              <img src="/favicon.svg" alt="" width="22" height="22" />
              <span>Fuel Route Planner</span>
            </button>
            <a className="header-link" href="/api/docs/">
              API docs
            </a>
          </header>

          <main>
            {state.status === 'idle' && (
              <div className="hero">
                <h1>Plan the cheapest fuel stops for a US truck trip</h1>
                <p>Real truck-stop prices, a 500-mile tank at 10 mpg, and one routing call.</p>
              </div>
            )}

            {showForm ? (
              <TripForm
                key={trip ? toSearchParams(trip).toString() : 'empty'}
                initial={trip ?? undefined}
                busy={state.status === 'loading'}
                onSubmit={plan}
                focusStart={focusForm}
              />
            ) : (
              <div className="trip-bar">
                <button
                  type="button"
                  className="secondary"
                  onClick={() => {
                    setEditing(true)
                    setSheetOpen(true)
                  }}
                >
                  Edit trip
                </button>
                <button type="button" className="secondary" onClick={goHome}>
                  New trip
                </button>
              </div>
            )}

            {state.status !== 'done' && state.status !== 'loading' && (
              <ExampleChips onPick={plan} busy={false} />
            )}

            <div className="panel-result">
              {state.status === 'loading' && <ResultSkeleton />}
              {state.status === 'error' && (
                <ErrorState error={state.error} onRetry={() => plan(state.trip)} />
              )}
              {state.status === 'done' && (
                <output className="visually-hidden">
                  Plan ready: {state.plan.totals.stops} fuel stops,{' '}
                  {money(state.plan.totals.fuel_cost_usd)}.
                </output>
              )}
              {state.status === 'done' && (
                <ResultView
                  plan={state.plan}
                  shareUrl={shareUrl}
                  activeStop={activeStop}
                  onActiveStopChange={setActiveStop}
                  onSelectStop={(sequence) =>
                    setFocus((last) => ({ sequence, key: (last?.key ?? 0) + 1 }))
                  }
                />
              )}
            </div>
          </main>

          <footer className="panel-footer">
            Prices from the assignment’s truck-stop list. Routes by Valhalla (FOSSGIS) and OSRM.
            Places from the US Census. Map © OpenStreetMap contributors.
          </footer>
        </div>
      </aside>
    </div>
  )
}
