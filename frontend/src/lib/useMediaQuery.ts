import { useSyncExternalStore } from 'react'

/** True while the media query matches; follows changes (window size, system theme). */
export function useMediaQuery(query: string): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const list = window.matchMedia(query)
      list.addEventListener('change', onChange)
      return () => list.removeEventListener('change', onChange)
    },
    () => window.matchMedia(query).matches,
    () => false,
  )
}

export const DARK = '(prefers-color-scheme: dark)'
export const MOBILE = '(max-width: 767px)'
export const REDUCED_MOTION = '(prefers-reduced-motion: reduce)'
