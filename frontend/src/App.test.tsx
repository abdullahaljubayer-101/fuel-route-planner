import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { jsonResponse, makePlan } from './test/fixtures'

function mockApi(planResponses: (() => Response)[]) {
  const queue = [...planResponses]
  return vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
    const url = String(input)
    if (url.startsWith('/api/v1/places/')) return Promise.resolve(jsonResponse([]))
    const next = queue.shift() ?? (() => jsonResponse(makePlan()))
    return Promise.resolve(next())
  })
}

beforeEach(() => {
  window.history.replaceState(null, '', '/')
})

describe('App', () => {
  it('plans an example trip in one click and puts it in the address bar', async () => {
    const fetchMock = mockApi([() => jsonResponse(makePlan())])
    const user = userEvent.setup()
    render(<App />)

    expect(
      screen.getByRole('heading', { name: 'Plan the cheapest fuel stops for a US truck trip' }),
    ).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Dallas → Denver/ }))

    expect(
      await screen.findByRole('heading', { name: 'Dallas, TX to Denver, CO' }),
    ).toBeInTheDocument()
    expect(window.location.search).toBe('?start=Dallas%2C+TX&finish=Denver%2C+CO')
    expect(String(fetchMock.mock.calls[0]?.[0])).toBe(
      '/api/v1/route-plans/?start=Dallas%2C+TX&finish=Denver%2C+CO',
    )
    expect(screen.getByText('$128.21')).toBeInTheDocument()
    expect(screen.getByText(/1 outside call/)).toBeInTheDocument()
    expect(document.title).toBe('Dallas, TX to Denver, CO · Fuel Route Planner')
    expect(screen.getByRole('link', { name: 'API docs' })).toHaveAttribute('href', '/api/docs/')
  })

  it('opens a shared link straight to the plan, and copies the link', async () => {
    window.history.replaceState(
      null,
      '',
      '/?start=Dallas%2C+TX&finish=Denver%2C+CO&stop_cost_usd=0',
    )
    const fetchMock = mockApi([() => jsonResponse(makePlan())])
    const user = userEvent.setup()
    render(<App />)

    expect(screen.getByText('Planning the route and fuel stops…')).toBeInTheDocument()
    await screen.findByRole('heading', { name: 'Dallas, TX to Denver, CO' })
    expect(String(fetchMock.mock.calls[0]?.[0])).toContain('stop_cost_usd=0')
    expect(screen.getByRole('radio', { name: '$0', hidden: true })).toBeChecked()

    await user.click(screen.getByRole('button', { name: 'Copy share link' }))
    // user-event stands in for the clipboard.
    expect(await navigator.clipboard.readText()).toBe(
      'http://localhost:3000/?start=Dallas%2C+TX&finish=Denver%2C+CO&stop_cost_usd=0',
    )
    expect(await screen.findByText('Link copied')).toBeInTheDocument()
  })

  it('shows a clear error with Try again', async () => {
    mockApi([
      () =>
        jsonResponse(
          { error: { code: 'upstream_error', message: 'The valhalla service failed.' } },
          502,
        ),
      () => jsonResponse(makePlan()),
    ])
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('button', { name: /Dallas → Denver/ }))

    const alert = await screen.findByRole('alert')
    expect(within(alert).getByText('Something went wrong')).toBeInTheDocument()
    expect(within(alert).getByText('The valhalla service failed.')).toBeInTheDocument()
    await user.click(within(alert).getByRole('button', { name: 'Try again' }))
    expect(
      await screen.findByRole('heading', { name: 'Dallas, TX to Denver, CO' }),
    ).toBeInTheDocument()
  })

  it('explains a trip that cannot be planned', async () => {
    mockApi([
      () =>
        jsonResponse(
          { error: { code: 'no_fuel_plan', message: 'The starting fuel lasts 25 miles.' } },
          422,
        ),
    ])
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('button', { name: /Los Angeles → New York/ }))
    const alert = await screen.findByRole('alert')
    expect(within(alert).getByText('This trip can’t be planned')).toBeInTheDocument()
    expect(within(alert).getByText(/more fuel at the start/)).toBeInTheDocument()
  })

  it('highlights a stop on the map while its table row is hovered', async () => {
    mockApi([() => jsonResponse(makePlan())])
    const user = userEvent.setup()
    const { container } = render(<App />)
    await user.click(screen.getByRole('button', { name: /Dallas → Denver/ }))
    const row = await screen.findByRole('row', { name: /Stop 2, PILOT #444/ })

    await user.hover(row)
    expect(container.querySelector('.pin.active')?.textContent).toBe('2')
    await user.unhover(row)
    expect(container.querySelector('.pin.active')).toBeNull()
  })

  it('goes back to the start page with the back button and the logo', async () => {
    mockApi([() => jsonResponse(makePlan())])
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('button', { name: /Dallas → Denver/ }))
    await screen.findByRole('heading', { name: 'Dallas, TX to Denver, CO' })

    window.history.replaceState(null, '', '/')
    act(() => window.dispatchEvent(new PopStateEvent('popstate')))
    expect(screen.getByRole('button', { name: /Dallas → Denver/ })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Dallas → Denver/ }))
    await screen.findByRole('heading', { name: 'Dallas, TX to Denver, CO' })
    await user.click(screen.getByRole('button', { name: 'Fuel Route Planner' }))
    expect(window.location.search).toBe('')
  })
})
