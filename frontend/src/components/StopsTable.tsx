import type { FuelStop } from '../api/types'
import { gallons, money, pricePerGallon } from '../lib/format'

interface Props {
  stops: FuelStop[]
  activeStop: number | null
  onActiveStopChange: (sequence: number | null) => void
}

export function StopsTable({ stops, activeStop, onActiveStopChange }: Props) {
  if (stops.length === 0) return null
  return (
    <div className="table-wrap">
      <table className="stops">
        <caption>Fuel stops, in driving order</caption>
        <thead>
          <tr>
            <th scope="col">#</th>
            <th scope="col">Stop</th>
            <th scope="col" className="num">
              Price
            </th>
            <th scope="col" className="num mile">
              Mile
            </th>
            <th scope="col" className="num">
              Buy
            </th>
            <th scope="col" className="num">
              Cost
            </th>
          </tr>
        </thead>
        <tbody>
          {stops.map((stop) => (
            <tr
              key={stop.sequence}
              className={stop.sequence === activeStop ? 'active' : undefined}
              tabIndex={0}
              aria-label={`Stop ${stop.sequence}, ${stop.name}`}
              onMouseEnter={() => onActiveStopChange(stop.sequence)}
              onMouseLeave={() => onActiveStopChange(null)}
              onFocus={() => onActiveStopChange(stop.sequence)}
              onBlur={() => onActiveStopChange(null)}
            >
              <td>
                <span className="badge">{stop.sequence}</span>
              </td>
              <td>
                <span className="stop-name">{stop.name}</span>
                <span className="stop-city">
                  {stop.city}, {stop.state}
                  <span className="mile-inline">
                    {' '}
                    · mile {Math.round(stop.route_mile).toLocaleString('en-US')}
                  </span>
                </span>
              </td>
              <td className="num">{pricePerGallon(stop.price_per_gallon)}</td>
              <td className="num mile">{Math.round(stop.route_mile).toLocaleString('en-US')}</td>
              <td className="num">{gallons(stop.gallons)}</td>
              <td className="num">{money(stop.cost_usd)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
