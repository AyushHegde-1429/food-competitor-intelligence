import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import App from './App'
import { MemoryRouter } from 'react-router-dom'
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

describe('Location screen', () => {
  it('shows an explicit empty state', async () => {
    mockApiGet.mockImplementation(async (path: string) => {
      if (path === '/meta/locations') return [] as never
      return {
        locations: [], location_count: 0, platforms: [], platform_count: 0,
        restaurant_count: 0, latest_successful_collection_at: null,
        freshness_distribution: { fresh: 0, recent: 0, aging: 0, stale: 0, unknown: 0 },
      } as never
    })
    render(<MemoryRouter><SelectionProvider><App /></SelectionProvider></MemoryRouter>)
    expect(await screen.findByText('No locations are available yet.')).toBeInTheDocument()
  })

  it('shows an error and retries', async () => {
    let attempts = 0
    mockApiGet.mockImplementation(async (path: string) => {
      if (path === '/meta/locations') {
        attempts += 1
        if (attempts === 1) throw new Error('Backend unavailable')
        return [] as never
      }
      return {
        locations: [], location_count: 0, platforms: [], platform_count: 0,
        restaurant_count: 0, latest_successful_collection_at: null,
        freshness_distribution: { fresh: 0, recent: 0, aging: 0, stale: 0, unknown: 0 },
      } as never
    })

    render(<MemoryRouter><SelectionProvider><App /></SelectionProvider></MemoryRouter>)
    expect(await screen.findByRole('alert')).toHaveTextContent('Backend unavailable')
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    await waitFor(() => expect(attempts).toBe(2))
  })

  it('shows the summary null fallback', async () => {
    mockApiGet.mockImplementation(async (path: string) => {
      if (path === '/meta/locations') return [{ country: 'UAE', city: 'Dubai', location: 'Dubai Silicon Oasis' }] as never
      return {
        locations: [], location_count: 1, platforms: ['Talabat'], platform_count: 1,
        restaurant_count: 1, latest_successful_collection_at: null,
        freshness_distribution: { fresh: 0, recent: 0, aging: 0, stale: 0, unknown: 1 },
      } as never
    })
    render(<MemoryRouter><SelectionProvider><App /></SelectionProvider></MemoryRouter>)
    expect(await screen.findByText(/no data yet/i)).toBeInTheDocument()
  })
})
