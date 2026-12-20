import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { jsonResponse } from '../test/fixtures'
import type { TripRequest } from '../lib/tripQuery'
import { TripForm } from './TripForm'

describe('TripForm', () => {
  it('sends the trip with the advanced options', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(() => Promise.resolve(jsonResponse([])))
    const onSubmit = vi.fn<(trip: TripRequest) => void>()
    const user = userEvent.setup()
    render(<TripForm busy={false} onSubmit={onSubmit} />)

    await user.type(screen.getByRole('combobox', { name: 'Start' }), 'Dallas, TX')
    await user.type(screen.getByRole('combobox', { name: 'Finish' }), 'Denver, CO')
    await user.click(screen.getByText('Advanced options'))
    fireEvent.change(screen.getByRole('slider'), { target: { value: '5' } })
    await user.click(screen.getByRole('radio', { name: '$0' }))
    await user.click(screen.getByRole('checkbox', { name: /Count the miles/ }))
    expect(screen.getByText(/25 miles/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Plan the cheapest fuel' }))

    expect(onSubmit).toHaveBeenCalledWith({
      start: 'Dallas, TX',
      finish: 'Denver, CO',
      startFuelFraction: 0.05,
      stopCostUsd: 0,
      countDetour: true,
    })
  })

  it('swaps start and finish, and starts from a given trip', async () => {
    const user = userEvent.setup()
    render(
      <TripForm
        busy
        onSubmit={() => {}}
        initial={{
          start: 'A, TX',
          finish: 'B, CO',
          startFuelFraction: 1,
          stopCostUsd: 10,
          countDetour: false,
        }}
      />,
    )
    await user.click(screen.getByRole('button', { name: 'Swap start and finish' }))
    expect(screen.getByRole('combobox', { name: 'Start' })).toHaveValue('B, CO')
    expect(screen.getByRole('combobox', { name: 'Finish' })).toHaveValue('A, TX')
    expect(screen.getByRole('button', { name: 'Planning…' })).toBeDisabled()
  })

  it('does not send an empty trip', async () => {
    const onSubmit = vi.fn<(trip: TripRequest) => void>()
    render(<TripForm busy={false} onSubmit={onSubmit} />)
    fireEvent.submit(screen.getByRole('form', { name: 'Plan a trip' }))
    expect(onSubmit).not.toHaveBeenCalled()
  })
})
