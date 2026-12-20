import type { Feature, FeatureCollection } from 'geojson'
import { LngLatBounds, Map as MapLibre, Marker, NavigationControl, setWorkerUrl } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { useEffect, useEffectEvent, useRef } from 'react'
import type { FuelStop, Plan } from '../api/types'
import { money, pricePerGallon } from '../lib/format'
import { MAP_STYLES, USA_BOUNDS, type MapPadding } from '../lib/mapStyles'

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

const ROUTE_SOURCE = 'route'

// MapLibre builds its worker's address at run time, which a bundler can't see; give it the file.
setWorkerUrl(workerUrl)

function routeData(plan: Plan | null): FeatureCollection {
  const line = plan?.geojson.features[0]
  return { type: 'FeatureCollection', features: line ? [line as Feature] : [] }
}

function addRouteLayers(map: MapLibre, plan: Plan | null) {
  if (map.getSource(ROUTE_SOURCE)) return
  map.addSource(ROUTE_SOURCE, { type: 'geojson', data: routeData(plan) })
  map.addLayer({
    id: 'route-casing',
    type: 'line',
    source: ROUTE_SOURCE,
    layout: { 'line-join': 'round', 'line-cap': 'round' },
    paint: { 'line-color': '#ffffff', 'line-width': 7, 'line-opacity': 0.85 },
  })
  map.addLayer({
    id: 'route-line',
    type: 'line',
    source: ROUTE_SOURCE,
    layout: { 'line-join': 'round', 'line-cap': 'round' },
    paint: { 'line-color': '#2563eb', 'line-width': 4 },
  })
}

function pin(className: string, text: string, label: string): HTMLDivElement {
  const element = document.createElement('div')
  element.className = `pin ${className}`
  element.textContent = text
  element.title = label
  element.setAttribute('aria-hidden', 'true') // the stop list is the accessible view
  return element
}

function stopLabel(stop: FuelStop): string {
  return `${stop.sequence}. ${stop.name}, ${stop.city}, ${stop.state}: ${pricePerGallon(stop.price_per_gallon)}/gal, ${money(stop.cost_usd)}`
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
  const mapRef = useRef<MapLibre | null>(null)
  const stopPins = useRef(new Map<number, HTMLDivElement>())

  const initialView = useEffectEvent(() => ({ scheme, padding }))
  const currentPlan = useEffectEvent(() => plan)
  const hover = useEffectEvent((sequence: number | null) => onActiveStopChange(sequence))
  const camera = useEffectEvent(() => ({ padding, duration: reducedMotion ? 0 : 900 }))
  const highlighted = useEffectEvent(() => activeStop)

  // Create the map once.
  useEffect(() => {
    if (!container.current) return
    const view = initialView()
    const map = new MapLibre({
      container: container.current,
      style: MAP_STYLES[view.scheme],
      bounds: USA_BOUNDS,
      fitBoundsOptions: { padding: view.padding },
      attributionControl: { compact: true },
      dragRotate: false,
      pitchWithRotate: false,
      touchPitch: false,
    })
    map.touchZoomRotate.disableRotation()
    map.addControl(new NavigationControl({ showCompass: false }), 'top-right')
    // A new style (light or dark) drops custom layers; add the route back each time.
    map.on('style.load', () => addRouteLayers(map, currentPlan()))
    mapRef.current = map
    return () => {
      map.remove()
      mapRef.current = null
    }
  }, [])

  // Light or dark tiles follow the system setting.
  useEffect(() => {
    mapRef.current?.setStyle(MAP_STYLES[scheme])
  }, [scheme])

  // Draw the plan: route line, pins, and fit it into the visible part of the map.
  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    const source = map.getSource(ROUTE_SOURCE)
    if (source && 'setData' in source) {
      ;(source as { setData: (data: FeatureCollection) => void }).setData(routeData(plan))
    }

    const markers: Marker[] = []
    const pins = stopPins.current
    pins.clear()
    const { padding: fitPadding, duration } = camera()
    if (plan) {
      const place = (element: HTMLElement, lon: number, lat: number) =>
        markers.push(new Marker({ element }).setLngLat([lon, lat]).addTo(map))
      place(pin('start', 'A', `Start: ${plan.start.label}`), plan.start.lon, plan.start.lat)
      place(pin('finish', 'B', `Finish: ${plan.finish.label}`), plan.finish.lon, plan.finish.lat)
      const active = highlighted()
      for (const stop of plan.fuel_stops) {
        const element = pin('stop', String(stop.sequence), stopLabel(stop))
        element.classList.toggle('active', stop.sequence === active)
        element.addEventListener('mouseenter', () => hover(stop.sequence))
        element.addEventListener('mouseleave', () => hover(null))
        pins.set(stop.sequence, element)
        place(element, stop.lon, stop.lat)
      }
      const bounds = new LngLatBounds()
      for (const [lon, lat] of plan.geojson.features[0].geometry.coordinates) {
        bounds.extend([lon, lat])
      }
      map.fitBounds(bounds, { padding: fitPadding, duration, maxZoom: 9 })
    } else {
      map.fitBounds(USA_BOUNDS, { padding: fitPadding, duration })
    }
    return () => {
      for (const marker of markers) marker.remove()
    }
  }, [plan])

  // The highlighted stop, from the list or from the map.
  useEffect(() => {
    for (const [sequence, element] of stopPins.current) {
      element.classList.toggle('active', sequence === activeStop)
    }
  }, [activeStop])

  // A stop picked in the list: move the map to it.
  useEffect(() => {
    const map = mapRef.current
    const stop = focus && currentPlan()?.fuel_stops.find((s) => s.sequence === focus.sequence)
    if (!map || !stop) return
    const { padding: focusPadding, duration } = camera()
    map.easeTo({
      center: [stop.lon, stop.lat],
      zoom: Math.max(map.getZoom(), 8),
      padding: focusPadding,
      duration,
    })
  }, [focus])

  return <div ref={container} className="map" />
}
