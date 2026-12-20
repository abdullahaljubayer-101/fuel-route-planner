import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { DARK, MOBILE } from './lib/useMediaQuery'
import { FakeMap } from './test/fakeLeaflet'
import { jsonResponse, makePlan } from './test/fixtures'
import { media } from './test/setup'

function mockApi(planResponses: (() => Response)[]) {
  const queue = [...planResponses]
  return vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
    const url = String(input)
    if (url.startsWith('/api/v1/places/')) return Promise.resolve(jsonResponse([]))
    const next = queue.shift() ?? (() => jsonResponse(makePlan()))
    return Promise.resolve(next())
  })
}

async function planDallasDenver() {
  const user = userEvent.setup()
  const view = render(<App />)
  await user.click(screen.getByRole('button', { name: 'Dallas → Denver' }))
  await screen.findByRole('heading', { name: 'Dallas, TX to Denver, CO' })
  return { user, ...view }
}

async function theMap(): Promise<FakeMap> {
  await waitFor(() => expect(FakeMap.instances.length).toBeGreaterThan(0))
  return FakeMap.instances.at(-1) as FakeMap
}

beforeEach(() => {
  window.history.replaceState(null, '', '/')
})

describe('App', () => {
  it('plans an example trip in one click: headline numbers, stops, address bar', async () => {
    const fetchMock = mockApi([() => jsonResponse(makePlan())])
    render(<App />)
    expect(
      screen.getByRole('heading', { name: 'Plan the cheapest fuel stops for a US truck trip' }),
    ).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Dallas → Denver' }))
    await screen.findByRole('heading', { name: 'Dallas, TX to Denver, CO' })

    expect(window.location.search).toBe('?start=Dallas%2C+TX&finish=Denver%2C+CO')
    expect(String(fetchMock.mock.calls[0]?.[0])).toBe(
      '/api/v1/route-plans/?start=Dallas%2C+TX&finish=Denver%2C+CO',
    )
    const stats = document.querySelector('dl.stats') as HTMLElement
    expect(within(stats).getByText('$128.21')).toBeInTheDocument()
    expect(within(stats).getByText('882 mi')).toBeInTheDocument()
    expect(within(stats).getByText('43')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Fuel stops (2)' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Stop 2:\s*PILOT #444/ })).toBeInTheDocument()
    expect(screen.getByText(/1 outside call/)).toBeInTheDocument()
    expect(screen.getByText('Plan ready: 2 fuel stops, $128.21.')).toBeInTheDocument()
    expect(document.title).toBe('Dallas, TX to Denver, CO · Fuel Route Planner')
    expect(screen.getByRole('link', { name: 'API docs' })).toHaveAttribute('href', '/api/docs/')

    const map = await theMap()
    expect(map.fitBounds).toHaveBeenCalled()
    expect(map.container.querySelectorAll('.pin')).toHaveLength(4) // A, B and two stops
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
    // The form is folded while the plan shows; Edit trip opens it with the link's options.
    expect(screen.queryByRole('form', { name: 'Plan a trip' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Edit trip' }))
    expect(screen.getByRole('combobox', { name: 'Start' })).toHaveValue('Dallas, TX')
    expect(screen.getByRole('radio', { name: '$0', hidden: true })).toBeChecked()
    expect(screen.getByText('changed')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Copy share link' }))
    expect(await navigator.clipboard.readText()).toBe(
      'http://localhost:3000/?start=Dallas%2C+TX&finish=Denver%2C+CO&stop_cost_usd=0',
    )
    expect(await screen.findByText('Link copied')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Plain map page' })).toHaveAttribute(
      'href',
      makePlan().map_url,
    )
  })

  it('shows a friendly error with Try again', async () => {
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
    await user.click(screen.getByRole('button', { name: 'Dallas → Denver' }))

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
    await user.click(screen.getByRole('button', { name: 'Los Angeles → New York' }))
    const alert = await screen.findByRole('alert')
    expect(within(alert).getByText('This trip can’t be planned')).toBeInTheDocument()
    expect(within(alert).getByText(/more fuel at the start/)).toBeInTheDocument()
  })

  it('links the stop list and the map both ways', async () => {
    mockApi([() => jsonResponse(makePlan())])
    const { user } = await planDallasDenver()
    const map = await theMap()
    const row = screen.getByRole('button', { name: /Stop 2:\s*PILOT #444/ })

    // List to map.
    await user.hover(row)
    expect(map.container.querySelector('.pin.active')?.textContent).toBe('2')
    await user.unhover(row)
    expect(map.container.querySelector('.pin.active')).toBeNull()

    // Map to list.
    const pin = [...map.container.querySelectorAll('.pin.stop')].find((p) => p.textContent === '1')
    fireEvent.mouseEnter(pin as Element)
    expect(screen.getByRole('button', { name: /Stop 1:\s*QUIKTRIP/ }).closest('li')).toHaveClass(
      'active',
    )
    fireEvent.mouseLeave(pin as Element)
    expect(
      screen.getByRole('button', { name: /Stop 1:\s*QUIKTRIP/ }).closest('li'),
    ).not.toHaveClass('active')

    // Picking a stop moves the map to it.
    await user.click(row)
    expect(map.setView).toHaveBeenCalled()
  })

  it('has keyboard shortcuts: / to search, Ctrl+Enter to plan', async () => {
    const fetchMock = mockApi([() => jsonResponse(makePlan())])
    const user = userEvent.setup()
    render(<App />)

    await user.keyboard('/')
    const start = screen.getByRole('combobox', { name: 'Start' })
    expect(start).toHaveFocus()
    await user.keyboard('Dallas, TX')
    await user.click(screen.getByRole('combobox', { name: 'Finish' }))
    await user.keyboard('Denver, CO{Control>}{Enter}{/Control}')

    await screen.findByRole('heading', { name: 'Dallas, TX to Denver, CO' })
    expect(String(fetchMock.mock.calls.at(-1)?.[0])).toBe(
      '/api/v1/route-plans/?start=Dallas%2C+TX&finish=Denver%2C+CO',
    )
  })

  it('starts a new trip with New trip, and opens the folded form with /', async () => {
    mockApi([() => jsonResponse(makePlan()), () => jsonResponse(makePlan())])
    const { user } = await planDallasDenver()
    expect(screen.queryByRole('combobox', { name: 'Start' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'New trip' }))
    expect(window.location.search).toBe('')
    expect(
      screen.getByRole('heading', { name: 'Plan the cheapest fuel stops for a US truck trip' }),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Dallas → Denver' }))
    await screen.findByRole('heading', { name: 'Dallas, TX to Denver, CO' })
    await user.keyboard('/')
    expect(screen.getByRole('combobox', { name: 'Start' })).toHaveFocus()
  })

  it('follows the system dark mode for the map tiles', async () => {
    media[DARK] = true
    mockApi([])
    render(<App />)
    const map = await theMap()
    expect(map.container).toHaveClass('tiles-dark')
  })

  it('turns the panel into a bottom sheet on a phone that drops to half height for a plan', async () => {
    media[MOBILE] = true
    mockApi([() => jsonResponse(makePlan())])
    const { user } = await planDallasDenver()
    const handle = screen.getByRole('button', { name: 'Show the details' })
    expect(handle).toHaveAttribute('aria-expanded', 'false')
    await user.click(handle)
    expect(screen.getByRole('button', { name: 'Show more map' })).toHaveAttribute(
      'aria-expanded',
      'true',
    )
  })

  it('goes back to the start page with the back button and the logo', async () => {
    mockApi([() => jsonResponse(makePlan())])
    const { user } = await planDallasDenver()

    window.history.replaceState(null, '', '/')
    act(() => window.dispatchEvent(new PopStateEvent('popstate')))
    expect(screen.getByRole('button', { name: 'Dallas → Denver' })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Dallas → Denver' }))
    await screen.findByRole('heading', { name: 'Dallas, TX to Denver, CO' })
    await user.click(screen.getByRole('button', { name: 'Fuel Route Planner' }))
    expect(window.location.search).toBe('')
    const map = await theMap()
    expect(map.container.querySelectorAll('.pin')).toHaveLength(0)
  })
})
