import { fireEvent, render } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { makePlan } from '../test/fixtures'
import { RouteMap } from './RouteMap'

describe('RouteMap', () => {
  it('draws start, finish and numbered stops, and reports hovering a stop', () => {
    const onActive = vi.fn<(sequence: number | null) => void>()
    const { container, rerender } = render(
      <RouteMap plan={makePlan()} activeStop={null} onActiveStopChange={onActive} />,
    )
    const pins = [...container.querySelectorAll('.pin')].map((pin) => pin.textContent)
    expect(pins).toEqual(['A', 'B', '1', '2'])

    const stop = container.querySelector('.pin.stop')?.parentElement
    fireEvent.mouseOver(stop!)
    expect(onActive).toHaveBeenLastCalledWith(1)

    rerender(<RouteMap plan={makePlan()} activeStop={2} onActiveStopChange={onActive} />)
    expect(container.querySelector('.pin.active')?.textContent).toBe('2')
  })
})
