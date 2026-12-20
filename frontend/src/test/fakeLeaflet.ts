// A stand-in for Leaflet's map: it records what the app asks the map to do and puts
// marker elements in the page, so tests can hover them like real pins.
import { vi } from 'vitest'

type Handler = () => void

export class FakeMap {
  static instances: FakeMap[] = []
  container: HTMLElement
  fitBounds = vi.fn<(bounds: unknown, options?: unknown) => void>()
  setView = vi.fn<(center: unknown, zoom: number, options?: unknown) => void>()
  constructor(container: HTMLElement) {
    this.container = container
    FakeMap.instances.push(this)
  }
  getZoom() {
    return 5
  }
  project(latLng: [number, number]) {
    return new FakePoint(latLng[1], latLng[0])
  }
  unproject(point: FakePoint) {
    return [point.y, point.x]
  }
  remove() {}
}

export class FakePoint {
  x: number
  y: number
  constructor(x: number, y: number) {
    this.x = x
    this.y = y
  }
  subtract(other: FakePoint) {
    return new FakePoint(this.x - other.x, this.y - other.y)
  }
}

class FakeLayer {
  map: FakeMap | null = null
  addTo(map: FakeMap) {
    this.map = map
    return this
  }
  remove() {
    this.map = null
  }
}

export class FakeMarker extends FakeLayer {
  element: HTMLElement
  latLng: [number, number]
  handlers: Record<string, Handler> = {}
  constructor(latLng: [number, number], options: { icon: { className: string; html: string } }) {
    super()
    this.latLng = latLng
    this.element = document.createElement('div')
    this.element.className = options.icon.className
    this.element.textContent = options.icon.html
  }
  on(event: string, handler: Handler) {
    this.handlers[event] = handler
    this.element.addEventListener(event === 'mouseover' ? 'mouseenter' : 'mouseleave', handler)
    return this
  }
  addTo(map: FakeMap) {
    map.container.appendChild(this.element)
    return super.addTo(map)
  }
  remove() {
    this.element.remove()
    super.remove()
  }
  getElement() {
    return this.element
  }
  setZIndexOffset() {
    return this
  }
}

export class FakePolyline extends FakeLayer {
  path: unknown
  style: Record<string, unknown>
  constructor(path: unknown, options: Record<string, unknown>) {
    super()
    this.path = path
    this.style = options
  }
  setStyle(style: Record<string, unknown>) {
    this.style = { ...this.style, ...style }
    return this
  }
}

const control = () => ({ addTo: () => undefined })

export const fakeLeaflet = {
  map: (container: HTMLElement) => new FakeMap(container),
  tileLayer: () => new FakeLayer(),
  marker: (latLng: [number, number], options: { icon: { className: string; html: string } }) =>
    new FakeMarker(latLng, options),
  polyline: (path: unknown, options: Record<string, unknown>) => new FakePolyline(path, options),
  divIcon: (options: { className: string; html: string }) => options,
  latLngBounds: (points: unknown) => ({ points }),
  point: (x: number, y: number) => new FakePoint(x, y),
  control: { zoom: control, attribution: control },
  Marker: FakeMarker,
}
