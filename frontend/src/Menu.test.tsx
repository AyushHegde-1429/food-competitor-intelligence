import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Menu, { menuStatusMessage, menuPageStatusMessage } from './Menu'
import { SelectionProvider } from './store/SelectionContext'

vi.mock('./api/client', () => ({
  apiGet: vi.fn(),
  ApiError: class ApiError extends Error {
    status: number
    detail: string
    constructor(status: number, detail: string) {
      super(detail); this.status = status; this.detail = detail
    }
  },
}))

import { apiGet } from './api/client'
const mockApiGet = vi.mocked(apiGet)

const path = '/menu?country=UAE&city=Dubai&location=Dubai%20Silicon%20Oasis&restaurant_id=McDonald%27s'

function renderMenu(initial = path) {
  return render(<MemoryRouter initialEntries={[initial]}><SelectionProvider><Menu /></SelectionProvider></MemoryRouter>)
}

function platform(status: any, overrides: any = {}) {
  return {
    platform: 'Talabat', restaurant: "McDonald's", location: 'Dubai Silicon Oasis',
    status, available: status === 'available', snapshot_id: 1,
    checked_at: '2026-11-25T20:00:00Z', age_minutes: 5,
    freshness_status: 'fresh', freshness_label: 'Fresh', should_refresh: false,
    invalid_item_count: 0, items_truncated: false, items: [], ...overrides,
  }
}

afterEach(() => vi.useRealTimers())

describe('menu status messages', () => {
  it('covers every platform status', () => {
    expect(menuStatusMessage('available')).toBe('Menu available')
    expect(menuStatusMessage('closed')).toContain('closed')
    expect(menuStatusMessage('empty')).toContain('empty menu')
    expect(menuStatusMessage('collection_failed')).toContain('failed')
    expect(menuStatusMessage('collection_partial')).toContain('partial')
    expect(menuStatusMessage('no_data')).toContain('No menu data')
    expect(menuStatusMessage('no_usable_items')).toContain('No usable')
    expect(menuStatusMessage('invalid')).toContain('invalid')
  })

  it('maps page errors', () => {
    expect(menuPageStatusMessage(422)).toContain('Missing')
    expect(menuPageStatusMessage(404)).toContain('not found')
    expect(menuPageStatusMessage(400)).toContain('ambiguous')
  })
})

describe('Menu screen', () => {
  it('shows null prices and unavailable items', async () => {
    mockApiGet.mockResolvedValue({
      restaurant: "McDonald's", restaurant_id: "McDonald's", location: 'Dubai Silicon Oasis',
      country: 'UAE', city: 'Dubai', q: null, limit: 50, limit_scope: 'per_platform',
      platforms: [platform('available', { items: [{
        name: 'Mystery', price: null, price_status: 'unknown', available: false,
        category: 'Sides', platform_item_id: null, platform: 'Talabat', restaurant: "McDonald's",
        location: 'Dubai Silicon Oasis', checked_at: '2026-11-25T20:00:00Z',
        status: 'available', freshness_status: 'fresh', freshness_label: 'Fresh',
      }] })],
    } as never)
    renderMenu()
    expect(await screen.findByText('Mystery')).toBeInTheDocument()
    expect(screen.getByText('Price unavailable')).toBeInTheDocument()
    expect(screen.getByText('Unavailable')).toBeInTheDocument()
  })

  it('shows truncation and invalid notices', async () => {
    mockApiGet.mockResolvedValue({
      restaurant: "McDonald's", restaurant_id: "McDonald's", location: 'Dubai Silicon Oasis',
      country: 'UAE', city: 'Dubai', q: null, limit: 100, limit_scope: 'per_platform',
      platforms: [platform('available', { invalid_item_count: 3, items_truncated: true })],
    } as never)
    renderMenu()
    expect(await screen.findByText(/3 items hidden/)).toBeInTheDocument()
    expect(screen.getByText(/Showing first 50 items/)).toBeInTheDocument()
  })

  it('keeps one working platform when another fails', async () => {
    mockApiGet.mockResolvedValue({
      restaurant: "McDonald's", restaurant_id: "McDonald's", location: 'Dubai Silicon Oasis',
      country: 'UAE', city: 'Dubai', q: null, limit: 50, limit_scope: 'per_platform',
      platforms: [
        platform('collection_failed'),
        platform('available', { platform: 'Noon Food', items: [{
          name: 'Burger', price: 12, price_status: 'valid', available: true,
          category: 'Meals', platform_item_id: 'b', platform: 'Noon Food', restaurant: "McDonald's",
          location: 'Dubai Silicon Oasis', checked_at: '2026-11-25T20:00:00Z',
          status: 'available', freshness_status: 'fresh', freshness_label: 'Fresh',
        }] }),
      ],
    } as never)
    renderMenu()
    expect(await screen.findByText('The latest collection failed')).toBeInTheDocument()
    expect(screen.getByText('Burger')).toBeInTheDocument()
  })

  it('debounces search to one request after 300 ms', async () => {
    mockApiGet.mockResolvedValue({
      restaurant: "McDonald's", restaurant_id: "McDonald's", location: 'Dubai Silicon Oasis',
      country: 'UAE', city: 'Dubai', q: null, limit: 50, limit_scope: 'per_platform', platforms: [],
    } as never)
    renderMenu()
    await screen.findByRole('heading', { name: 'Menu' })
    await waitFor(() => expect(mockApiGet.mock.calls.length).toBeGreaterThanOrEqual(1))
    const callsAfterInitial = mockApiGet.mock.calls.length
    fireEvent.change(screen.getByPlaceholderText('Search by item name'), { target: { value: 'Burger' } })
    await new Promise((resolve) => window.setTimeout(resolve, 299))
    expect(mockApiGet.mock.calls.length).toBe(callsAfterInitial)
    await new Promise((resolve) => window.setTimeout(resolve, 20))
    await waitFor(() => expect(mockApiGet.mock.calls.length).toBe(callsAfterInitial + 1))
  })

  it('restores URL params and caps limit at 100', async () => {
    mockApiGet.mockResolvedValue({
      restaurant: "McDonald's", restaurant_id: "McDonald's", location: 'Dubai Silicon Oasis',
      country: 'UAE', city: 'Dubai', q: 'burger', limit: 100, limit_scope: 'per_platform', platforms: [],
    } as never)
    renderMenu(`${path}&q=burger`)
    expect(await screen.findByDisplayValue('burger')).toBeInTheDocument()
    const checkbox = screen.getByRole('checkbox', { name: 'Show up to 100' })
    fireEvent.click(checkbox)
    await waitFor(() => expect(mockApiGet.mock.calls.some((call) => String(call[0]).includes('limit=100'))).toBe(true))
  })

  it('shows no-search-match state', async () => {
    mockApiGet.mockResolvedValue({
      restaurant: "McDonald's", restaurant_id: "McDonald's", location: 'Dubai Silicon Oasis',
      country: 'UAE', city: 'Dubai', q: 'nothing', limit: 50, limit_scope: 'per_platform', platforms: [platform('available')],
    } as never)
    renderMenu(`${path}&q=nothing`)
    expect(await screen.findByText('No items match your search.')).toBeInTheDocument()
  })
})
