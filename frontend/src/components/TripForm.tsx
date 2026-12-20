import {
  useEffect,
  useEffectEvent,
  useId,
  useRef,
  useState,
  type FormEvent,
  type RefObject,
} from 'react'
import { IS_MAC } from '../lib/platform'
import { DEFAULT_OPTIONS, type TripRequest } from '../lib/tripQuery'
import { PlaceInput } from './PlaceInput'

interface Props {
  initial?: TripRequest
  busy: boolean
  onSubmit: (trip: TripRequest) => void
  /** Put the cursor in Start when the form opens. */
  focusStart?: boolean
}

const STOP_COST_CHOICES = [0, 10, 25]

/** "/" from anywhere on the page jumps to the start field, as in most search-first apps. */
function useSlashToFocus(target: RefObject<HTMLInputElement | null>) {
  useEffect(() => {
    function onKey(event: globalThis.KeyboardEvent) {
      if (event.key !== '/' || event.metaKey || event.ctrlKey || event.altKey) return
      const el = event.target
      if (
        el instanceof HTMLInputElement ||
        el instanceof HTMLTextAreaElement ||
        (el instanceof HTMLElement && el.isContentEditable)
      )
        return
      event.preventDefault()
      target.current?.focus()
      target.current?.select()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [target])
}

export function TripForm({ initial, busy, onSubmit, focusStart = false }: Props) {
  const [start, setStart] = useState(initial?.start ?? '')
  const [finish, setFinish] = useState(initial?.finish ?? '')
  const [fuelPercent, setFuelPercent] = useState(
    Math.round((initial?.startFuelFraction ?? DEFAULT_OPTIONS.startFuelFraction) * 100),
  )
  const [stopCost, setStopCost] = useState(initial?.stopCostUsd ?? DEFAULT_OPTIONS.stopCostUsd)
  const [countDetour, setCountDetour] = useState(
    initial?.countDetour ?? DEFAULT_OPTIONS.countDetour,
  )
  const ids = { fuel: useId(), cost: useId(), detour: useId(), keys: useId() }
  const startField = useRef<HTMLInputElement>(null)
  useSlashToFocus(startField)
  useEffect(() => {
    if (focusStart) startField.current?.focus()
  }, [focusStart])

  function send() {
    if (!start.trim() || !finish.trim()) return
    onSubmit({
      start,
      finish,
      startFuelFraction: fuelPercent / 100,
      stopCostUsd: stopCost,
      countDetour,
    })
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    send()
  }

  // Ctrl or Cmd + Enter plans from anywhere, even with the suggestion list open.
  const sendFromShortcut = useEffectEvent(send)
  useEffect(() => {
    function onKey(event: globalThis.KeyboardEvent) {
      if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) {
        event.preventDefault()
        sendFromShortcut()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const changed =
    fuelPercent !== 100 ||
    stopCost !== DEFAULT_OPTIONS.stopCostUsd ||
    countDetour !== DEFAULT_OPTIONS.countDetour

  return (
    <form
      className="trip-form"
      onSubmit={submit}
      aria-label="Plan a trip"
      aria-describedby={ids.keys}
    >
      <div className="places">
        <PlaceInput
          ref={startField}
          label="Start"
          value={start}
          onChange={setStart}
          placeholder="City, address or lat,lon"
        />
        <PlaceInput
          label="Finish"
          value={finish}
          onChange={setFinish}
          placeholder="City, address or lat,lon"
        />
        <button
          type="button"
          className="swap icon-button"
          aria-label="Swap start and finish"
          title="Swap start and finish"
          onClick={() => {
            setStart(finish)
            setFinish(start)
          }}
        >
          <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
            <path
              d="M5 2.5v10M5 12.5 2.5 10M5 12.5 7.5 10M11 13.5v-10M11 3.5 8.5 6M11 3.5 13.5 6"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </button>
      </div>

      <details className="advanced">
        <summary>
          Advanced options
          {changed && <span className="badge">changed</span>}
        </summary>
        <div className="field">
          <div className="field-head">
            <label htmlFor={ids.fuel}>Fuel at the start</label>
            <span className="value">
              {fuelPercent}% · {(fuelPercent * 5).toLocaleString('en-US')} miles
            </span>
          </div>
          <input
            id={ids.fuel}
            type="range"
            min={5}
            max={100}
            step={5}
            value={fuelPercent}
            onChange={(event) => setFuelPercent(Number(event.target.value))}
            aria-describedby={`${ids.fuel}-help`}
            aria-valuetext={`${fuelPercent}% of a tank, ${fuelPercent * 5} miles`}
          />
          <p id={`${ids.fuel}-help`} className="help">
            A full tank covers the first 500 miles, so that fuel isn’t bought on the trip. Lower it
            to plan from a nearly empty tank.
          </p>
        </div>

        <fieldset className="field">
          <legend>Time cost of each stop</legend>
          <div className="segmented">
            {STOP_COST_CHOICES.map((choice) => (
              <label key={choice}>
                <input
                  type="radio"
                  name={ids.cost}
                  value={choice}
                  checked={stopCost === choice}
                  onChange={() => setStopCost(choice)}
                />
                <span>${choice}</span>
              </label>
            ))}
          </div>
          <p className="help">
            Each stop takes the driver’s time. At $10 the plan won’t stop just to save a few cents.
            It’s never added to the fuel bill. $0 gives the strictly cheapest fuel.
          </p>
        </fieldset>

        <div className="field checkbox">
          <input
            id={ids.detour}
            type="checkbox"
            checked={countDetour}
            onChange={(event) => setCountDetour(event.target.checked)}
            aria-describedby={`${ids.detour}-help`}
          />
          <label htmlFor={ids.detour}>Count the miles to each stop and back</label>
          <p id={`${ids.detour}-help`} className="help">
            Stops are within 2 miles of the route. When this is on, those extra miles use fuel too.
          </p>
        </div>
      </details>

      <button type="submit" className="primary" disabled={busy}>
        {busy ? 'Planning…' : 'Plan the cheapest fuel'}
      </button>
      <p id={ids.keys} className="shortcuts">
        <kbd>/</kbd> to search · <kbd>{IS_MAC ? '⌘' : 'Ctrl'}</kbd> <kbd>Enter</kbd> to plan
      </p>
    </form>
  )
}
