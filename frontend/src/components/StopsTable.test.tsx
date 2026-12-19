import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { makePlan } from '../test/fixtures'
import { StopsTable } from './StopsTable'

describe('StopsTable', () => {
  it('lists every stop and reports hover and focus', () => {
    const onActive = vi.fn<(sequence: number | null) => void>()
    const { stops } = { stops: makePlan().fuel_stops }
    render(<StopsTable stops={stops} activeStop={2} onActiveStopChange={onActive} />)
    const rows = screen.getAllByRole('row').slice(1)
    expect(rows).toHaveLength(2)
    expect(within(rows[0]!).getByText('QUIKTRIP #333')).toBeInTheDocument()
    expect(within(rows[0]!).getByText('$2.949')).toBeInTheDocument()
    expect(within(rows[0]!).getByText('$112.71')).toBeInTheDocument()
    expect(rows[1]).toHaveClass('active')

    fireEvent.mouseEnter(rows[0]!)
    expect(onActive).toHaveBeenLastCalledWith(1)
    fireEvent.mouseLeave(rows[0]!)
    expect(onActive).toHaveBeenLastCalledWith(null)
    fireEvent.focus(rows[1]!)
    expect(onActive).toHaveBeenLastCalledWith(2)
  })

  it('shows nothing when no stop is needed', () => {
    const { container } = render(
      <StopsTable stops={[]} activeStop={null} onActiveStopChange={() => {}} />,
    )
    expect(container).toBeEmptyDOMElement()
  })
})
