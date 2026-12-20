import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'
import { FakeMap, fakeLeaflet } from './fakeLeaflet'

vi.mock('leaflet', () => ({ default: fakeLeaflet }))

/** Media queries the tests can switch: dark mode, phone width, reduced motion. */
export const media: Record<string, boolean> = {}

beforeEach(() => {
  for (const key of Object.keys(media)) delete media[key]
  FakeMap.instances = []
  window.matchMedia = (query: string) =>
    ({
      matches: media[query] ?? false,
      media: query,
      addEventListener: () => {},
      removeEventListener: () => {},
    }) as unknown as MediaQueryList
})

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})
