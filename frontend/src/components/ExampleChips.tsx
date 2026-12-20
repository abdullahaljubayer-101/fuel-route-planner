import { EXAMPLE_TRIPS, type TripRequest } from '../lib/tripQuery'

export function ExampleChips({
  onPick,
  busy,
}: {
  onPick: (trip: TripRequest) => void
  busy: boolean
}) {
  return (
    <div className="examples">
      <p className="examples-label" id="examples-label">
        Or try an example
      </p>
      <ul className="chips" aria-labelledby="examples-label">
        {EXAMPLE_TRIPS.map((example) => (
          <li key={example.id}>
            <button
              type="button"
              className="chip"
              disabled={busy}
              onClick={() => onPick(example.trip)}
              title={example.detail}
            >
              {example.title}
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
