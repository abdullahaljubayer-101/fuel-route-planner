// A stand-in for maplibre-gl: jsdom has no WebGL. It records what the app asks the map to do
// and puts marker elements in the page, so tests can hover them like real pins.
import { vi } from 'vitest'

export class FakeMap {
  static instances: FakeMap[] = []
  container: HTMLElement
  style: string
  sources: Record<string, { setData: (data: unknown) => void }> = {}
  fitBounds = vi.fn<(bounds: unknown, options?: unknown) => void>()
  easeTo = vi.fn<(options: unknown) => void>()
  setStyle = vi.fn<(style: string) => void>((style) => {
    this.style = style
  })
  touchZoomRotate = { disableRotation: () => {} }

  constructor(options: { container: HTMLElement; style: string }) {
    this.container = options.container
    this.style = options.style
    FakeMap.instances.push(this)
  }

  on(event: string, callback: () => void) {
    if (event === 'style.load') callback()
    return this
  }
  addControl() {
    return this
  }
  getSource(id: string) {
    return this.sources[id]
  }
  addSource(id: string) {
    this.sources[id] = { setData: () => {} }
  }
  addLayer() {}
  getZoom() {
    return 5
  }
  remove() {}
}

export class FakeMarker {
  element: HTMLElement
  lngLat: [number, number] = [0, 0]
  constructor(options: { element: HTMLElement }) {
    this.element = options.element
  }
  setLngLat(lngLat: [number, number]) {
    this.lngLat = lngLat
    return this
  }
  addTo(map: FakeMap) {
    map.container.appendChild(this.element)
    return this
  }
  remove() {
    this.element.remove()
  }
}

export class FakeBounds {
  points: [number, number][] = []
  extend(point: [number, number]) {
    this.points.push(point)
    return this
  }
}

export class FakeNavigationControl {
  readonly position = 'top-right'
}

export const fakeMapLibre = {
  Map: FakeMap,
  Marker: FakeMarker,
  LngLatBounds: FakeBounds,
  NavigationControl: FakeNavigationControl,
  setWorkerUrl: () => {},
}
