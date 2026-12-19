import L, { type LatLngBoundsExpression, type LatLngTuple } from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, useMemo } from 'react'
import { MapContainer, Marker, Polyline, Popup, TileLayer, useMap } from 'react-leaflet'
import type { FuelStop, Plan } from '../api/types'
import { gallons, money, pricePerGallon } from '../lib/format'

interface Props {
  plan: Plan
  activeStop: number | null
  onActiveStopChange: (sequence: number | null) => void
}

function pinIcon(text: string, className: string): L.DivIcon {
  return L.divIcon({
    className: '',
    html: `<span class="pin ${className}">${text}</span>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
    popupAnchor: [0, -16],
  })
}

function FitBounds({ bounds }: { bounds: LatLngBoundsExpression }) {
  const map = useMap()
  useEffect(() => {
    map.fitBounds(bounds, { padding: [32, 32] })
  }, [map, bounds])
  return null
}

function StopMarker({
  stop,
  active,
  onActiveStopChange,
}: {
  stop: FuelStop
  active: boolean
  onActiveStopChange: Props['onActiveStopChange']
}) {
  const icon = useMemo(
    () => pinIcon(String(stop.sequence), active ? 'stop active' : 'stop'),
    [stop.sequence, active],
  )
  return (
    <Marker
      position={[stop.lat, stop.lon]}
      icon={icon}
      title={`Stop ${stop.sequence}: ${stop.name}`}
      zIndexOffset={active ? 2000 : 1000}
      eventHandlers={{
        mouseover: () => onActiveStopChange(stop.sequence),
        mouseout: () => onActiveStopChange(null),
      }}
    >
      <Popup>
        <strong>
          {stop.sequence}. {stop.name}
        </strong>
        <br />
        {stop.address}, {stop.city}, {stop.state}
        <br />
        {pricePerGallon(stop.price_per_gallon)} a gallon · buy {gallons(stop.gallons)} for{' '}
        {money(stop.cost_usd)}
        <br />
        Mile {Math.round(stop.route_mile).toLocaleString('en-US')} of the route
      </Popup>
    </Marker>
  )
}

export function RouteMap({ plan, activeStop, onActiveStopChange }: Props) {
  const line = useMemo<LatLngTuple[]>(
    () => plan.geojson.features[0].geometry.coordinates.map(([lon, lat]) => [lat, lon]),
    [plan],
  )
  const bounds = useMemo(() => L.latLngBounds(line), [line])
  const startIcon = useMemo(() => pinIcon('A', 'start'), [])
  const finishIcon = useMemo(() => pinIcon('B', 'finish'), [])

  return (
    <MapContainer
      className="route-map"
      bounds={bounds}
      boundsOptions={{ padding: [32, 32] }}
      scrollWheelZoom
      aria-label={`Map of the route from ${plan.start.label} to ${plan.finish.label}`}
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        maxZoom={19}
      />
      <FitBounds bounds={bounds} />
      <Polyline positions={line} pathOptions={{ color: '#4338ca', weight: 5, opacity: 0.85 }} />
      <Marker position={[plan.start.lat, plan.start.lon]} icon={startIcon} title="Start">
        <Popup>Start: {plan.start.label}</Popup>
      </Marker>
      <Marker position={[plan.finish.lat, plan.finish.lon]} icon={finishIcon} title="Finish">
        <Popup>Finish: {plan.finish.label}</Popup>
      </Marker>
      {plan.fuel_stops.map((stop) => (
        <StopMarker
          key={stop.sequence}
          stop={stop}
          active={stop.sequence === activeStop}
          onActiveStopChange={onActiveStopChange}
        />
      ))}
    </MapContainer>
  )
}
