// OpenStreetMap's standard raster tiles, drawn grey (light) or inverted grey (dark) with CSS
// filters, so the route and the stops carry the only colour on the map.
export const TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
export const TILE_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'

/** The lower 48 states, shown before a trip is planned: [south-west, north-east] as [lat, lon]. */
export const USA_BOUNDS: [[number, number], [number, number]] = [
  [24.5, -124.8],
  [49.4, -66.9],
]

export interface MapPadding {
  top: number
  right: number
  bottom: number
  left: number
}
