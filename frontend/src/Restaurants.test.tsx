import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import Restaurants, { statusMessage } from './Restaurants'
import { SelectionProvider, useSelection } from './store/SelectionContext'

vi.mock('./api/client', () => ({
  apiGet: vi.fn(),
  ApiError: class ApiError extends Error {
    status: number
    detail: string
    constructor(status: number, detail: string) {
      super(detail)
      this.status = status
      this.detail = detail
    }
  },
}))

import { apiGet } from './api/client'
const mockApiGet = vi.mocked(apiGet)

function SelectionProbe() {
  const { selection } = useSelection()
  return <output aria-label="Current selection">{JSON.stringify(selection)}</output>
}

function renderScreen(path = '/restaurants?country=UAE&city=Dubai&location=Dubai%20Silicon%20Oasis') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <SelectionProvider>
        <Restaurants />
        <SelectionProbe />
      </SelectionProvider>
    </MemoryRouter>,
  )
}

describe('restaurant status messages', () => {
  it('maps 422, 404, 400, and other statuses', () => {
    expect(statusMessage(422)).toContain('Missing location')
    expect(statusMessage(404)).toContain('Unknown location')
    expect(statusMessage(400)).toContain('ambiguous')
    expect(statusMessage(500, 'Backend unavailable')).toContain('Backend unavailable')
  })
})

describe('Restaurants', () => {
  it('shows empty state', async () => {
    mockApiGet.mockResolvedValue([] as never)
    renderScreen()
    expect(await screen.findByText('No restaurants are available at this location.')).toBeInTheDocument()
  })

  it('shows grouped platform cards and the single-platform message', async () => {
    mockApiGet.mockResolvedValue([
      { restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Talabat', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: 'https://www.talabat.com/uae/restaurant/example' },
      { restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Noon Food', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: null },
      { restaurant: 'Jazeel', restaurant_id: 'Jazeel', platform: 'Talabat', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: 'https://www.talabat.com/uae/restaurant/jazeel' },
    ] as never)
    renderScreen()
    expect(await screen.findByText('McDonald\'s')).toBeInTheDocument()
    expect(screen.getAllByText('Talabat').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Noon Food').length).toBeGreaterThan(0)
    expect(screen.getByText('Only on Talabat, comparison not possible')).toBeInTheDocument()
  })

  it('searches restaurant names and filters by available platform', async () => {
    mockApiGet.mockResolvedValue([
      { restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Talabat', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: null },
      { restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Noon Food', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: null },
      { restaurant: 'Jazeel', restaurant_id: 'Jazeel', platform: 'Talabat', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: null },
    ] as never)
    renderScreen()
    expect(await screen.findByText("McDonald's")).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Noon Food' }))
    expect(screen.getByText("McDonald's")).toBeInTheDocument()
    expect(screen.queryByText('Jazeel')).not.toBeInTheDocument()
    await userEvent.type(screen.getByRole('searchbox', { name: 'Search restaurants' }), 'not found')
    expect(screen.getByText('No restaurants match this search.')).toBeInTheDocument()
  })

  it('shows menu match only when a parity response contains a non-empty pair', async () => {
    mockApiGet.mockImplementation(async (path: string) => {
      if (path.startsWith('/meta/restaurants')) return [
        { restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Talabat', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: null },
        { restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Noon Food', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: null },
      ] as never
      return {
        restaurant: "McDonald's", country: 'UAE', city: 'Dubai', location: 'Dubai Silicon Oasis',
        matched_count: 70, union_count: 100, parity_rate: 0.7,
        talabat_only_count: 20, noon_only_count: 10,
      } as never
    })
    renderScreen()
    expect(await screen.findByText('Menu match 70%')).toBeInTheDocument()
  })

  it('hides parity if analytics has no matched menu pair', async () => {
    mockApiGet.mockImplementation(async (path: string) => {
      if (path.startsWith('/meta/restaurants')) return [
        { restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Talabat', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: null },
        { restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Noon Food', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: null },
      ] as never
      return {
        restaurant: "McDonald's", country: 'UAE', city: 'Dubai', location: 'Dubai Silicon Oasis',
        matched_count: 0, union_count: 5, parity_rate: 0,
        talabat_only_count: 5, noon_only_count: 0,
      } as never
    })
    renderScreen()
    expect(await screen.findByText("McDonald's")).toBeInTheDocument()
    expect(screen.queryByText(/Menu match/)).not.toBeInTheDocument()
  })

  it('stores platform handoff URLs with the selected restaurant', async () => {
    mockApiGet.mockResolvedValue([
      { restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Talabat', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: 'https://www.talabat.com/uae/restaurant/example' },
      { restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Noon Food', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: null },
    ] as never)
    renderScreen()
    expect(await screen.findByText("McDonald's")).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Select restaurant' }))
    expect(screen.getByLabelText('Current selection')).toHaveTextContent(
      '"handoffUrls":{"Talabat":"https://www.talabat.com/uae/restaurant/example","Noon Food":null}',
    )
  })

  it('retries after an error', async () => {
    let attempts = 0
    mockApiGet.mockImplementation(async () => {
      attempts += 1
      if (attempts === 1) throw new Error('Offline')
      return [] as never
    })
    renderScreen()
    expect(await screen.findByRole('alert')).toHaveTextContent('Network failure')
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    await waitFor(() => expect(attempts).toBe(2))
  })

  it('restores location values from URL params', async () => {
    mockApiGet.mockResolvedValue([] as never)
    renderScreen('/restaurants?country=UAE&city=Dubai&location=Dubai%20Silicon%20Oasis')
    expect(await screen.findByText('UAE · Dubai · Dubai Silicon Oasis')).toBeInTheDocument()
  })

  it('maps missing query params to 422 state', async () => {
    renderScreen('/restaurants')
    expect(await screen.findByRole('alert')).toHaveTextContent('Missing location')
  })
})
