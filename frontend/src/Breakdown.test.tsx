import { useEffect, useRef } from 'react'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Breakdown from './Breakdown'
import fixtureJson from './test/fixtures/both-complete.json?raw'
import type { BasketComparisonResponse, BasketItemReason } from './api/types'
import { apiPost } from './api/client'
import { BasketProvider, useBasket } from './store/BasketContext'
import { SelectionProvider, useSelection } from './store/SelectionContext'

vi.mock('./api/client', () => ({
  apiPost: vi.fn(),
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

const mockApiPost = vi.mocked(apiPost)
const response = JSON.parse(fixtureJson) as BasketComparisonResponse

function withPartialCaptureReasons(): BasketComparisonResponse {
  const synthetic = structuredClone(response)
  const platform = synthetic.platforms[0]
  const rejectedReason: BasketItemReason = 'rejected_price'
  const incompleteReason: BasketItemReason = 'not_found_in_incomplete_capture'
  platform.completeness_status = 'partial'
  platform.status = 'partial'
  platform.complete = false
  platform.items = [
    {
      requested_name: 'Rejected Bowl',
      matched_name: null,
      quantity: 1,
      unit_price: null,
      line_total: null,
      available: false,
      reason: rejectedReason,
      availability_note: 'Price was rejected during collection',
    },
    {
      requested_name: 'Not Captured Bowl',
      matched_name: null,
      quantity: 1,
      unit_price: null,
      line_total: null,
      available: false,
      reason: incompleteReason,
      availability_note: 'Not found in an incomplete capture',
    },
  ]
  platform.matched_items = []
  platform.missing_items = platform.items
  platform.confidence_reasons = [...new Set([
    ...platform.confidence_reasons,
    'snapshot_partial_capture',
  ])]
  return synthetic
}

function BreakdownHarness() {
  const { selection, selectLocation, selectRestaurant } = useSelection()
  const { addItem } = useBasket()
  const seeded = useRef(false)

  useEffect(() => {
    selectLocation({ country: response.country, city: response.city, location: response.location })
  }, [selectLocation])

  useEffect(() => {
    if (selection.location && !selection.restaurantId) selectRestaurant(response.restaurant)
  }, [selection.location, selection.restaurantId, selectRestaurant])

  useEffect(() => {
    if (!selection.restaurantId || seeded.current) return
    seeded.current = true
    for (const item of response.items) {
      for (let count = 0; count < item.quantity; count += 1) addItem(item.name)
    }
  }, [addItem, selection.restaurantId])

  return <Breakdown />
}

function renderBreakdown() {
  return render(
    <MemoryRouter>
      <SelectionProvider>
        <BasketProvider><BreakdownHarness /></BasketProvider>
      </SelectionProvider>
    </MemoryRouter>,
  )
}

afterEach(() => vi.clearAllMocks())

describe('Price breakdown', () => {
  it('displays the API-provided subtotal plus fee estimate without calling it a final total', async () => {
    mockApiPost.mockResolvedValue(response)
    renderBreakdown()
    const panel = await screen.findByRole('tabpanel', { name: 'Talabat' })
    expect(mockApiPost.mock.calls[0][0]).toBe('/cart/compare')
    expect(within(panel).getByText('Items subtotal').parentElement).toHaveTextContent('AED 52.00')
    expect(within(panel).getByText('Estimated service fee').parentElement)
      .toHaveTextContent('Unverified')
    const delivery = within(panel).getByText('Delivery fee').parentElement
    expect(delivery).toHaveTextContent('Depends on your address')
    expect(delivery).not.toHaveTextContent('AED 0.00')
    expect(within(panel).getByText('Tax').parentElement).toHaveTextContent('Not available')
    const itemPlusFee = within(panel)
      .getByText('Items + estimated service fee (excludes delivery and tax)').parentElement
    expect(itemPlusFee).toHaveTextContent(
      `AED ${response.platforms[0].items_plus_service_fee_estimate?.toFixed(2)}`,
    )
    expect(itemPlusFee).toHaveTextContent('excludes delivery, tax, and cash handling fees')
    expect(panel).toHaveTextContent('This is not a final checkout amount')
    expect(panel).not.toHaveTextContent('Not provided by API')
    expect(panel).not.toHaveTextContent('Estimated total')
  })

  it('switches platforms with tabs and uses Noon Food cash-fee details', async () => {
    mockApiPost.mockResolvedValue(response)
    renderBreakdown()
    const noonTab = await screen.findByRole('tab', { name: 'Noon Food' })
    fireEvent.click(noonTab)
    expect(noonTab).toHaveAttribute('aria-selected', 'true')
    const panel = screen.getByRole('tabpanel', { name: 'Noon Food' })
    const cashFee = within(panel).getByText('Cash handling fee').parentElement
    expect(cashFee).toHaveTextContent('AED 2.00')
    expect(cashFee).toHaveTextContent('applies only to cash payments')

    fireEvent.keyDown(noonTab, { key: 'ArrowLeft' })
    expect(screen.getByRole('tab', { name: 'Talabat' })).toHaveAttribute('aria-selected', 'true')
  })

  it('shows partial capture and item-specific reasons from a synthetic API response', async () => {
    mockApiPost.mockResolvedValue(withPartialCaptureReasons())
    renderBreakdown()
    const panel = await screen.findByRole('tabpanel', { name: 'Talabat' })

    expect(within(panel).getByRole('note')).toHaveTextContent('This menu was only partly captured')
    expect(within(panel).getByText('Price unavailable for this item')).toBeInTheDocument()
    expect(within(panel).getByText('Not found. This menu was only partly captured.')).toBeInTheDocument()
  })
})
