import { EXAMPLE_TRIPS, type TripRequest } from '../lib/tripQuery'

export function Intro({
  onExample,
  busy,
}: {
  onExample: (trip: TripRequest) => void
  busy: boolean
}) {
  return (
    <section className="intro" aria-labelledby="intro-title">
      <h1 id="intro-title">Plan the cheapest fuel stops for a US truck trip</h1>
      <p className="lead">
        Enter a start and a finish. The planner finds the route, checks 6,600 truck stops and their
        prices along it, and tells you where to fill up, how much to buy and what the fuel costs.
        The truck goes 500 miles on a tank, at 10 miles a gallon.
      </p>
      <h2 className="examples-title">Try an example</h2>
      <ul className="examples">
        {EXAMPLE_TRIPS.map((example) => (
          <li key={example.id}>
            <button type="button" disabled={busy} onClick={() => onExample(example.trip)}>
              <span className="example-title">{example.title}</span>
              <span className="example-detail">{example.detail}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
