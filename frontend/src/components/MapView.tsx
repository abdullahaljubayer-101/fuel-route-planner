import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, useEffectEvent, useRef } from 'react'
import type { FuelStop, Plan } from '../api/types'
import { money, pricePerGallon } from '../lib/format'
import { TILE_ATTRIBUTION, TILE_URL, USA_BOUNDS, type MapPadding } from '../lib/mapStyles'

interface Props {
  plan: Plan | null
  scheme: 'light' | 'dark'
  /** Room taken by the panel or sheet, so the route is drawn in the visible part. */
  padding: MapPadding
  reducedMotion: boolean
  activeStop: number | null
  onActiveStopChange: (sequence: number | null) => void
  /** A stop picked in the list: the map moves to it. `key` changes on every pick. */
  focus: { sequence: number; key: number } | null
}

const ROUTE = { light: '#2563eb', dark: '#3b82f6' }
const CASING = { light: '#ffffff', dark: '#0c0c0e' }

function pinIcon(className: string, text: string): L.DivIcon {
  return L.divIcon({
    className: `pin ${className}`,
    html: text,
    iconSize: [22, 22],
    iconAnchor: [11, 11],
  })
}

function stopLabel(stop: FuelStop): string {
  return `${stop.sequence}. ${stop.name}, ${stop.city}, ${stop.state}: ${pricePerGallon(stop.price_per_gallon)}/gal, ${money(stop.cost_usd)}`
}

function fitOptions(padding: MapPadding, animate: boolean): L.FitBoundsOptions {
  return {
    paddingTopLeft: [padding.left, padding.top],
    paddingBottomRight: [padding.right, padding.bottom],
    animate,
    maxZoom: 9,
  }
}

/** The full-screen map: route line, start (A), finish (B) and numbered fuel stops. */
export default function MapView({
  plan,
  scheme,
  padding,
  reducedMotion,
  activeStop,
  onActiveStopChange,
  focus,
}: Props) {
  const container = useRef<HTMLDivElement>(null)
  const mapRef = useRef<L.Map | null>(null)
  const stopMarkers = useRef(new Map<number, L.Marker>())
  const lines = useRef<L.Polyline[]>([])

  const initialPadding = useEffectEvent(() => padding)
  const currentPlan = useEffectEvent(() => plan)
  const hover = useEffectEvent((sequence: number | null) => onActiveStopChange(sequence))
  const view = useEffectEvent(() => ({ padding, animate: !reducedMotion, scheme }))
  const highlighted = useEffectEvent(() => activeStop)

  // Create the map once.
  useEffect(() => {
    if (!container.current) return
    const map = L.map(container.current, {
      zoomControl: false,
      attributionControl: false,
      zoomSnap: 0.25,
    })
    L.control.zoom({ position: 'topright' }).addTo(map)
    L.control.attribution({ prefix: false, position: 'bottomright' }).addTo(map)
    L.tileLayer(TILE_URL, { attribution: TILE_ATTRIBUTION, maxZoom: 18 }).addTo(map)
    map.fitBounds(USA_BOUNDS, fitOptions(initialPadding(), false))
    mapRef.current = map
    return () => {
      map.remove()
      mapRef.current = null
    }
  }, [])

  // Draw the plan: route line, pins, and fit it into the visible part of the map.
  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    const { padding: fitPadding, animate, scheme: tone } = view()
    const layers: L.Layer[] = []
    const markers = stopMarkers.current
    markers.clear()
    lines.current = []
    if (plan) {
      const path = plan.geojson.features[0].geometry.coordinates.map(
        ([lon, lat]) => [lat, lon] as L.LatLngTuple,
      )
      const casing = L.polyline(path, { color: CASING[tone], weight: 7, opacity: 0.85 })
      const line = L.polyline(path, { color: ROUTE[tone], weight: 4, opacity: 1 })
      lines.current = [casing, line]
      layers.push(casing, line)
      const pin = (className: string, text: string, lat: number, lon: number, title: string) => {
        const marker = L.marker([lat, lon], {
          icon: pinIcon(className, text),
          keyboard: false,
          title,
        })
        layers.push(marker)
        return marker
      }
      pin('start', 'A', plan.start.lat, plan.start.lon, `Start: ${plan.start.label}`)
      pin('finish', 'B', plan.finish.lat, plan.finish.lon, `Finish: ${plan.finish.label}`)
      for (const stop of plan.fuel_stops) {
        const marker = pin('stop', String(stop.sequence), stop.lat, stop.lon, stopLabel(stop))
        marker.on('mouseover', () => hover(stop.sequence))
        marker.on('mouseout', () => hover(null))
        markers.set(stop.sequence, marker)
      }
      for (const layer of layers) layer.addTo(map)
      // The stop list carries the same facts for screen readers.
      for (const layer of layers) {
        if (layer instanceof L.Marker) layer.getElement()?.setAttribute('aria-hidden', 'true')
      }
      const active = highlighted()
      if (active !== null) markers.get(active)?.getElement()?.classList.add('active')
      map.fitBounds(L.latLngBounds(path), fitOptions(fitPadding, animate))
    } else {
      map.fitBounds(USA_BOUNDS, fitOptions(fitPadding, animate))
    }
    return () => {
      for (const layer of layers) layer.remove()
    }
  }, [plan])

  // The route's outline follows light and dark mode.
  useEffect(() => {
    const [casing, line] = lines.current
    casing?.setStyle({ color: CASING[scheme] })
    line?.setStyle({ color: ROUTE[scheme] })
  }, [scheme])

  // The highlighted stop, from the list or from the map.
  useEffect(() => {
    for (const [sequence, marker] of stopMarkers.current) {
      const element = marker.getElement()
      element?.classList.toggle('active', sequence === activeStop)
      if (sequence === activeStop) marker.setZIndexOffset(1000)
      else marker.setZIndexOffset(0)
    }
  }, [activeStop])

  // A stop picked in the list: move the map to it.
  useEffect(() => {
    const map = mapRef.current
    const stop = focus && currentPlan()?.fuel_stops.find((s) => s.sequence === focus.sequence)
    if (!map || !stop) return
    const { padding: focusPadding, animate } = view()
    // Centre the stop in the visible part of the map, beside the panel or above the sheet.
    const zoom = Math.max(map.getZoom(), 8)
    const target = map.project([stop.lat, stop.lon], zoom)
    const offset = L.point(
      (focusPadding.left - focusPadding.right) / 2,
      (focusPadding.top - focusPadding.bottom) / 2,
    )
    map.setView(map.unproject(target.subtract(offset), zoom), zoom, { animate })
  }, [focus])

  return <div ref={container} className={`map tiles-${scheme}`} />
}
