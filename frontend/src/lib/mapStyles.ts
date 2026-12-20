// OpenFreeMap: free vector tiles from OpenStreetMap data, no key; MapLibre adds the attribution.
export const MAP_STYLES = {
  light: 'https://tiles.openfreemap.org/styles/positron',
  dark: 'https://tiles.openfreemap.org/styles/dark',
} as const

/** The lower 48 states, shown before a trip is planned. */
export const USA_BOUNDS: [[number, number], [number, number]] = [
  [-124.8, 24.5],
  [-66.9, 49.4],
]

export interface MapPadding {
  top: number
  right: number
  bottom: number
  left: number
}
