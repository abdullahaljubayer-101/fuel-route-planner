import { useId, useState, type FormEvent } from 'react'
import { DEFAULT_OPTIONS, type TripRequest } from '../lib/tripQuery'
import { PlaceInput } from './PlaceInput'

interface Props {
  initial?: TripRequest
  busy: boolean
  onSubmit: (trip: TripRequest) => void
}

const STOP_COST_CHOICES = [0, 10, 25]

export function TripForm({ initial, busy, onSubmit }: Props) {
  const [start, setStart] = useState(initial?.start ?? '')
  const [finish, setFinish] = useState(initial?.finish ?? '')
  const [fuelPercent, setFuelPercent] = useState(
    Math.round((initial?.startFuelFraction ?? DEFAULT_OPTIONS.startFuelFraction) * 100),
  )
  const [stopCost, setStopCost] = useState(initial?.stopCostUsd ?? DEFAULT_OPTIONS.stopCostUsd)
  const [countDetour, setCountDetour] = useState(
    initial?.countDetour ?? DEFAULT_OPTIONS.countDetour,
  )
  const ids = { fuel: useId(), cost: useId(), detour: useId() }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!start.trim() || !finish.trim()) return
    onSubmit({
      start,
      finish,
      startFuelFraction: fuelPercent / 100,
      stopCostUsd: stopCost,
      countDetour,
    })
  }

  return (
    <form className="trip-form card" onSubmit={submit} aria-label="Plan a trip">
      <div className="places">
        <PlaceInput label="Start" value={start} onChange={setStart} placeholder="Los Angeles, CA" />
        <button
          type="button"
          className="swap"
          aria-label="Swap start and finish"
          title="Swap start and finish"
          onClick={() => {
            setStart(finish)
            setFinish(start)
          }}
        >
          ⇅
        </button>
        <PlaceInput label="Finish" value={finish} onChange={setFinish} placeholder="New York, NY" />
      </div>
      <p className="hint">A US city (“Dallas, TX”), an address, or coordinates (“32.78,-96.80”).</p>

      <details className="advanced">
        <summary>Advanced</summary>
        <div className="field">
          <label htmlFor={ids.fuel}>
            Fuel at the start: <strong>{fuelPercent}%</strong> of a tank (
            {(fuelPercent * 5).toLocaleString('en-US')} miles)
          </label>
          <input
            id={ids.fuel}
            type="range"
            min={5}
            max={100}
            step={5}
            value={fuelPercent}
            onChange={(event) => setFuelPercent(Number(event.target.value))}
            aria-describedby={`${ids.fuel}-help`}
          />
          <p id={`${ids.fuel}-help`} className="help">
            A full tank covers the first 500 miles, so that fuel is not bought on the trip. Lower it
            to plan from a nearly empty tank.
          </p>
        </div>

        <fieldset className="field">
          <legend>Time cost of each fuel stop</legend>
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
            It is never added to the fuel bill. $0 gives the strictly cheapest fuel.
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
            Stops are within 2 miles of the route. When this is on, the extra miles use fuel too.
          </p>
        </div>
      </details>

      <button type="submit" className="primary" disabled={busy}>
        {busy ? 'Planning…' : 'Plan the cheapest fuel'}
      </button>
    </form>
  )
}
