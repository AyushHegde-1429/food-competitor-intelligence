import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import Restaurants, { statusMessage } from './Restaurants'
import { SelectionProvider } from './store/SelectionContext'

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

function renderScreen(path = '/restaurants?country=UAE&city=Dubai&location=Dubai%20Silicon%20Oasis') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <SelectionProvider>
        <Restaurants />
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
      { restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Talabat', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai' },
      { restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Noon Food', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai' },
      { restaurant: 'Jazeel', restaurant_id: 'Jazeel', platform: 'Talabat', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai' },
    ] as never)
    renderScreen()
    expect(await screen.findByText('McDonald\'s')).toBeInTheDocument()
    expect(screen.getByText('Platforms: Noon Food, Talabat')).toBeInTheDocument()
    expect(screen.getByText('Only on Talabat, comparison not possible')).toBeInTheDocument()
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
    expect(await screen.findByText('UAE / Dubai / Dubai Silicon Oasis')).toBeInTheDocument()
  })

  it('maps missing query params to 422 state', async () => {
    renderScreen('/restaurants')
    expect(await screen.findByRole('alert')).toHaveTextContent('Missing location')
  })
})
