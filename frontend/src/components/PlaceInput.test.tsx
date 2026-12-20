import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { jsonResponse } from '../test/fixtures'
import { PlaceInput } from './PlaceInput'

const DALLAS = [
  { label: 'Dallas, TX', name: 'Dallas', state: 'TX', lat: 32.8, lon: -96.8, radius_miles: 10 },
  { label: 'Dallas, GA', name: 'Dallas', state: 'GA', lat: 33.9, lon: -84.8, radius_miles: 2 },
]

function Harness({ onValue }: { onValue: (value: string) => void }) {
  const [value, setValue] = useState('')
  return (
    <PlaceInput
      label="Start"
      value={value}
      placeholder="City, ST"
      debounceMs={0}
      onChange={(next) => {
        setValue(next)
        onValue(next)
      }}
    />
  )
}

describe('PlaceInput', () => {
  it('suggests places from our own API and picks one with the keyboard', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockImplementation(() => Promise.resolve(jsonResponse(DALLAS)))
    const onValue = vi.fn<(value: string) => void>()
    const user = userEvent.setup()
    render(<Harness onValue={onValue} />)

    const box = screen.getByRole('combobox', { name: 'Start' })
    await user.type(box, 'Dal')
    const options = await screen.findAllByRole('option')
    expect(options).toHaveLength(2)
    expect(box).toHaveAttribute('aria-expanded', 'true')
    expect(String(fetchMock.mock.calls.at(-1)?.[0])).toContain('/api/v1/places/?q=Dal')

    expect(box).toHaveAttribute('aria-activedescendant', options[0]?.id) // best match first
    await user.keyboard('{ArrowDown}{ArrowDown}{ArrowUp}')
    expect(box).toHaveAttribute('aria-activedescendant', options[1]?.id)
    await user.keyboard('{Enter}')
    expect(box).toHaveValue('Dallas, GA')
    expect(onValue).toHaveBeenLastCalledWith('Dallas, GA')
    expect(screen.queryByRole('option')).not.toBeInTheDocument()
  })

  it('picks with the mouse, and Escape closes the list', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(() => Promise.resolve(jsonResponse(DALLAS)))
    const user = userEvent.setup()
    render(<Harness onValue={() => {}} />)
    const box = screen.getByRole('combobox', { name: 'Start' })

    await user.type(box, 'Dal')
    await screen.findAllByRole('option')
    await user.keyboard('{Escape}')
    expect(box).toHaveAttribute('aria-expanded', 'false')
    await user.keyboard('{ArrowUp}') // closed: arrow up does nothing
    expect(box).toHaveAttribute('aria-expanded', 'false')

    await user.type(box, 'l')
    await user.click((await screen.findAllByRole('option'))[0]!)
    expect(box).toHaveValue('Dallas, TX')
  })

  it('keeps the list closed when Escape comes before the suggestions', async () => {
    let answer: (response: Response) => void = () => {}
    vi.spyOn(globalThis, 'fetch').mockImplementation(
      () => new Promise<Response>((resolve) => (answer = resolve)),
    )
    const user = userEvent.setup()
    render(<Harness onValue={() => {}} />)
    const box = screen.getByRole('combobox', { name: 'Start' })

    await user.type(box, 'Dal')
    await waitFor(() => expect(globalThis.fetch).toHaveBeenCalled())
    await user.keyboard('{Escape}')
    answer(jsonResponse(DALLAS))
    await waitFor(() => expect(box).toHaveAttribute('aria-expanded', 'false'))
    expect(screen.queryByRole('option')).not.toBeInTheDocument()
  })

  it('does not search for one letter, and ignores a failed search', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('offline'))
    const user = userEvent.setup()
    render(<Harness onValue={() => {}} />)
    const box = screen.getByRole('combobox', { name: 'Start' })
    await user.type(box, 'D')
    expect(fetchMock).not.toHaveBeenCalled()
    await user.type(box, 'a')
    await waitFor(() => expect(fetchMock).toHaveBeenCalled())
    expect(screen.queryByRole('option')).not.toBeInTheDocument()
    expect(box).toHaveValue('Da')
  })
})
