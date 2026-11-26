import { useEffect, useRef } from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Compare, { comparisonErrorMessage } from './Compare'
import { apiPost, ApiError } from './api/client'
import type {
  BasketComparisonResponse,
  BasketItemRequest,
  BasketItemResult,
  BasketPlatformResult,
} from './api/types'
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
const defaultHandoffUrls = {
  Talabat: 'https://www.talabat.com/uae/restaurant/example',
  'Noon Food': 'https://food.noon.com/uae-en/outlet/EXAMPLE/',
}
const originalClipboardDescriptor = Object.getOwnPropertyDescriptor(navigator, 'clipboard')
const originalExecCommandDescriptor = Object.getOwnPropertyDescriptor(document, 'execCommand')
const collectedAt = '2026-10-06T17:15:48.732744'
const sharedItems: BasketItemRequest[] = [
  { name: '1 pc McPops', quantity: 1 },
  { name: '3 pcs Chicken Tenders', quantity: 1 },
  { name: '3 pcs Chicken Tenders Large Meal', quantity: 1 },
]
const hotcakeItem: BasketItemRequest = { name: '3 Pcs Hotcake Meal With Banana', quantity: 1 }

function itemResult(
  requestedName: string,
  matchedName: string | null,
  unitPrice: number | null,
): BasketItemResult {
  return {
    requested_name: requestedName,
    matched_name: matchedName,
    quantity: 1,
    unit_price: unitPrice,
    line_total: unitPrice,
    available: matchedName !== null,
  }
}

function platformResult(
  platform: string,
  itemNames: string[],
  overrides: Partial<BasketPlatformResult> = {},
): BasketPlatformResult {
  const prices = [5, 16, 31, 24]
  const matchedItems = itemNames.map((name, index) => itemResult(
    name,
    platform === 'Noon Food' ? name.replace('pc McPops', 'Pc Mcpops').replace('3 pcs', '3 Pcs') : name,
    prices[index] ?? 24,
  ))
  return {
    platform,
    available: true,
    status: 'complete',
    current_availability: 'available',
    latest_collection_status: 'success',
    snapshot_id: platform === 'Talabat' ? 95 : 74,
    snapshot_location: 'Dubai Silicon Oasis',
    collected_at: platform === 'Talabat' ? collectedAt : '2026-10-06T17:15:04.254672',
    age_minutes: 73179,
    freshness_status: 'stale',
    freshness_label: 'Prices may be outdated — checked 50 days ago',
    should_refresh: true,
    items: matchedItems,
    matched_items: matchedItems,
    missing_items: [],
    item_subtotal: 52,
    delivery_fee: 0,
    service_fee: null,
    discount: null,
    tax: null,
    known_total: 52,
    estimated_total: null,
    total_status: 'partial',
    complete: true,
    confidence: 'low',
    cartly_score: platform === 'Talabat' ? 70.9 : 75.3,
    score_band: 'good',
    component_scores: {
      price: 100,
      completeness: 100,
      freshness: 0,
      rating: platform === 'Talabat' ? 92 : 86,
      eta: platform === 'Talabat' ? null : 50,
      fee_transparency: 33.33333333333333,
    },
    score_reasons: [
      'Lowest comparable basket cost',
      'Pricing snapshot is stale',
      'Some fee fields are unknown',
    ],
    score_confidence: 'low',
    trust_confidence_level: 'LOW',
    confidence_reasons: [
      'snapshot_stale',
      'unknown_major_fees:service_fee',
      'unknown_cost_components:service_fee,discount,tax',
      'insufficient_real_checkout_validation_evidence',
    ],
    unknown_cost_components: ['service_fee', 'discount', 'tax'],
    checkout_validation_evidence_exists: false,
    checkout_validation_sample_count: 0,
    ...overrides,
  }
}

const realCompleteFixture: BasketComparisonResponse = {
  restaurant: "McDonald's",
  country: 'UAE',
  city: 'Dubai',
  location: 'Dubai Silicon Oasis',
  items: sharedItems,
  requested_items: sharedItems,
  platforms: [
    platformResult('Talabat', sharedItems.map((item) => item.name)),
    platformResult('Noon Food', sharedItems.map((item) => item.name)),
  ],
  cheapest_platform: 'Noon Food',
  best_overall_platform: 'Noon Food',
  best_deal_platform: null,
  savings: 0,
  comparison: {
    cheapest_platform: 'Noon Food',
    best_overall_platform: 'Noon Food',
    best_deal_platform: null,
    savings: 0,
    savings_percentage: 0,
    comparison_basis: 'known_total',
    winner_reason: 'Equal basket cost',
    winner_confidence: 'low',
  },
  trust: {
    confidence_level: 'LOW',
    confidence_reasons: [
      'insufficient_real_checkout_validation_evidence',
      'snapshot_stale',
      'unknown_cost_components:service_fee,discount,tax',
    ],
    freshness_by_platform: { Talabat: 'stale', 'Noon Food': 'stale' },
    unknown_cost_components_by_platform: {
      Talabat: ['service_fee', 'discount', 'tax'],
      'Noon Food': ['service_fee', 'discount', 'tax'],
    },
    checkout_validation_evidence_exists: false,
    checkout_validation_samples_by_platform: { Talabat: 0, 'Noon Food': 0 },
    high_confidence_validation_minimum: 5,
  },
}

function withNoonOnlyItem(): BasketComparisonResponse {
  const response = structuredClone(realCompleteFixture)
  const requested = [...sharedItems, hotcakeItem]
  response.items = requested
  response.requested_items = requested
  response.platforms[0] = {
    ...response.platforms[0],
    status: 'partial',
    complete: false,
    items: [...response.platforms[0].items, itemResult(hotcakeItem.name, null, null)],
    missing_items: [itemResult(hotcakeItem.name, null, null)],
    cartly_score: null,
    score_band: 'ineligible',
    component_scores: { ...response.platforms[0].component_scores, price: null, completeness: 0 },
    confidence_reasons: ['requested_basket_incomplete', ...response.platforms[0].confidence_reasons],
  }
  response.platforms[1] = {
    ...response.platforms[1],
    items: [...response.platforms[1].items, itemResult(hotcakeItem.name, hotcakeItem.name, 24)],
    matched_items: [...response.platforms[1].matched_items, itemResult(hotcakeItem.name, hotcakeItem.name, 24)],
    item_subtotal: 76,
    known_total: 76,
  }
  response.cheapest_platform = 'Noon Food'
  response.comparison = {
    ...response.comparison,
    savings: null,
    savings_percentage: null,
    winner_reason: 'Only complete basket available',
  }
  response.savings = null
  return response
}

function withExtraItem(response: BasketComparisonResponse): BasketComparisonResponse {
  const next = structuredClone(response)
  const extra = itemResult('Side', 'Side', 3)
  next.items = [...next.items, { name: 'Side', quantity: 1 }]
  next.requested_items = next.items
  next.platforms = next.platforms.map((platform) => ({
    ...platform,
    items: [...platform.items, extra],
    matched_items: [...platform.matched_items, extra],
    item_subtotal: (platform.item_subtotal ?? 0) + 3,
    known_total: (platform.known_total ?? 0) + 3,
  }))
  return next
}

function CompareHarness({
  initialItems = sharedItems,
  handoffUrls = defaultHandoffUrls,
}: {
  initialItems?: BasketItemRequest[]
  handoffUrls?: Record<string, string | null>
}) {
  const { selection, selectLocation, selectRestaurant } = useSelection()
  const { addItem, items } = useBasket()
  const seeded = useRef(false)

  useEffect(() => {
    selectLocation({ country: 'UAE', city: 'Dubai', location: 'Dubai Silicon Oasis' })
  }, [selectLocation])

  useEffect(() => {
    if (selection.location && !selection.restaurantId) selectRestaurant("McDonald's", handoffUrls)
  }, [selection.location, selection.restaurantId, selectRestaurant, handoffUrls])

  useEffect(() => {
    if (!selection.restaurantId || seeded.current) return
    seeded.current = true
    for (const item of initialItems) {
      for (let quantity = 0; quantity < item.quantity; quantity += 1) addItem(item.name)
    }
  }, [addItem, initialItems, selection.restaurantId])

  return (
    <>
      <Compare />
      <output aria-label="Basket contents">{items.map((item) => item.name).join('|')}</output>
      <button type="button" onClick={() => addItem('Side')}>Add extra item</button>
    </>
  )
}

function renderCompare(
  initialItems?: BasketItemRequest[],
  handoffUrls: Record<string, string | null> = defaultHandoffUrls,
) {
  return render(
    <MemoryRouter>
      <SelectionProvider>
        <BasketProvider><CompareHarness initialItems={initialItems} handoffUrls={handoffUrls} /></BasketProvider>
      </SelectionProvider>
    </MemoryRouter>,
  )
}

afterEach(() => {
  vi.clearAllMocks()
  if (originalClipboardDescriptor) {
    Object.defineProperty(navigator, 'clipboard', originalClipboardDescriptor)
  } else {
    Reflect.deleteProperty(navigator, 'clipboard')
  }
  if (originalExecCommandDescriptor) {
    Object.defineProperty(document, 'execCommand', originalExecCommandDescriptor)
  } else {
    Reflect.deleteProperty(document, 'execCommand')
  }
})

function mockClipboard(writeText = vi.fn().mockResolvedValue(undefined)) {
  Object.defineProperty(navigator, 'clipboard', {
    configurable: true,
    value: { writeText },
  })
  return writeText
}

describe('comparison errors', () => {
  it('maps HTTP and network errors to clear messages', () => {
    expect(comparisonErrorMessage(422)).toContain('Missing or invalid')
    expect(comparisonErrorMessage(404)).toContain('No valid menu data')
    expect(comparisonErrorMessage(400)).toContain('ambiguous')
    expect(comparisonErrorMessage(500, 'failed')).toContain('failed')
  })

  it.each([
    [422, 'Missing or invalid'],
    [404, 'No valid menu data'],
    [400, 'ambiguous'],
  ])('shows the %s API error and retries', async (status, message) => {
    mockApiPost.mockRejectedValueOnce(new ApiError(status, 'request error'))
    mockApiPost.mockResolvedValueOnce(realCompleteFixture)
    renderCompare()
    expect(await screen.findByText(new RegExp(String(message), 'i'))).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    await screen.findByText('Same price on both')
    expect(mockApiPost).toHaveBeenCalledTimes(2)
  })

  it('shows network failure with retry', async () => {
    mockApiPost.mockRejectedValueOnce(new Error('offline'))
    mockApiPost.mockResolvedValueOnce(realCompleteFixture)
    renderCompare()
    expect(await screen.findByText(/Network failure/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    await screen.findByText('Same price on both')
  })
})

describe('comparison results', () => {
  it('renders the complete-vs-complete real response and equal-cost banner', async () => {
    mockApiPost.mockResolvedValue(realCompleteFixture)
    renderCompare()
    expect(await screen.findByText('Same price on both')).toBeInTheDocument()
    expect(mockApiPost.mock.calls[0][0]).toBe('/cart/compare')
    expect(mockApiPost.mock.calls[0][1]).toEqual({
      restaurant: "McDonald's",
      country: 'UAE',
      city: 'Dubai',
      location: 'Dubai Silicon Oasis',
      items: sharedItems,
    })
    expect(mockApiPost.mock.calls[0][2]).toHaveProperty('signal')
    expect(screen.getAllByText('Your full basket is available')).toHaveLength(2)
    expect(screen.getByText('Savings: AED 0.00 on known costs only; unknown fees are not included.')).toBeInTheDocument()
    expect(screen.queryByText('Lowest comparable cost')).not.toBeInTheDocument()
    expect(screen.getAllByText('AED 0.00')).toHaveLength(2)
    expect(screen.getByText(/Estimated from menu data collected/)).toHaveTextContent(
      'Final prices are confirmed on the platform at checkout.',
    )
    expect(screen.queryByText(/Cartly Score/i)).not.toBeInTheDocument()
  })

  it('shows one incomplete platform as muted, lists missing items, and does not badge it', async () => {
    mockApiPost.mockResolvedValue(withNoonOnlyItem())
    renderCompare([...sharedItems, hotcakeItem])
    expect(await screen.findByText('Only platform with your full basket: Noon Food')).toBeInTheDocument()
    expect(screen.getByText('Missing: 3 Pcs Hotcake Meal With Banana')).toBeInTheDocument()
    expect(screen.getByText('Partial, not comparable').parentElement).toHaveTextContent('AED 52.00')
    expect(screen.getByRole('article', { name: 'Talabat comparison' })).toHaveClass('incomplete')
    expect(screen.getByRole('article', { name: 'Talabat comparison' })).not.toHaveTextContent('Lowest comparable cost')
  })

  it('shows no complete-platform winner when every platform is incomplete', async () => {
    const response = withNoonOnlyItem()
    response.platforms = response.platforms.map((platform) => ({
      ...platform,
      status: 'partial',
      complete: false,
      missing_items: [itemResult('3 Pcs Hotcake Meal With Banana', null, null)],
    }))
    response.comparison = {
      ...response.comparison,
      cheapest_platform: null,
      winner_reason: null,
      comparison_basis: null,
      savings: null,
      savings_percentage: null,
    }
    response.cheapest_platform = null
    response.savings = null
    mockApiPost.mockResolvedValue(response)
    renderCompare([...sharedItems, hotcakeItem])
    expect(await screen.findByText('No platform has your full basket')).toBeInTheDocument()
    expect(screen.queryByText(/Savings:/)).not.toBeInTheDocument()
  })

  it('shows the exact fees as unavailable instead of treating nulls as zero', async () => {
    mockApiPost.mockResolvedValue(realCompleteFixture)
    renderCompare()
    await screen.findByText('Same price on both')
    expect(screen.getAllByText('Not available').length).toBeGreaterThanOrEqual(6)
    expect(screen.getAllByText('Unknown cost components: Service fee, Discount, Tax')).toHaveLength(2)
  })

  it('labels an items-only comparison without presenting it as a full total', async () => {
    const response = structuredClone(realCompleteFixture)
    response.comparison.comparison_basis = 'item_subtotal'
    response.comparison.winner_reason = 'Lower item subtotal'
    response.comparison.cheapest_platform = 'Talabat'
    response.comparison.savings = 4
    response.platforms[0] = { ...response.platforms[0], item_subtotal: 48, known_total: 48 }
    response.savings = 4
    response.cheapest_platform = 'Talabat'
    mockApiPost.mockResolvedValue(response)
    renderCompare()
    expect(await screen.findByText('Cheaper on items only: Talabat')).toBeInTheDocument()
    expect(screen.getAllByText('Items subtotal').length).toBeGreaterThan(0)
    expect(screen.queryByText(/Estimated total/i)).not.toBeInTheDocument()
  })

  it('warns when snapshots are stale or need refreshing and explains validation evidence', async () => {
    mockApiPost.mockResolvedValue(realCompleteFixture)
    renderCompare()
    expect(await screen.findAllByText('Prices may be outdated or need refreshing.')).toHaveLength(2)
    expect(screen.getAllByText(/^Prices were checked .* ago\. Confirm them on (Talabat|Noon Food)\.$/)).toHaveLength(2)
    expect(screen.getAllByText('Not yet checked against a real checkout.')).toHaveLength(2)
  })

  it('renders safe direct handoff links for each platform', async () => {
    mockApiPost.mockResolvedValue(realCompleteFixture)
    renderCompare()
    await screen.findByText('Same price on both')
    for (const [platform, url] of Object.entries(defaultHandoffUrls)) {
      expect(screen.getByRole('link', { name: `Open on ${platform}` })).toHaveAttribute('href', url)
      expect(screen.getByRole('link', { name: `Open on ${platform}` })).toHaveAttribute('target', '_blank')
      expect(screen.getByRole('link', { name: `Open on ${platform}` })).toHaveAttribute(
        'rel',
        'noopener noreferrer',
      )
    }
  })

  it('disables handoff when a platform is unavailable or has no configured URL', async () => {
    const response = structuredClone(realCompleteFixture)
    response.platforms[0] = { ...response.platforms[0], available: false }
    mockApiPost.mockResolvedValue(response)
    renderCompare(undefined, { Talabat: defaultHandoffUrls.Talabat, 'Noon Food': null })
    await screen.findByText('Same price on both')
    expect(screen.getByRole('button', { name: 'Open on Talabat' })).toBeDisabled()
    expect(screen.getByText('This platform is unavailable.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Open on Noon Food' })).toBeDisabled()
    expect(screen.getByText('No direct restaurant link is available.')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Open on Talabat' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Open on Noon Food' })).not.toBeInTheDocument()
  })

  it('copies platform-specific matched names and missing items without prices', async () => {
    const writeText = mockClipboard()
    mockApiPost.mockResolvedValue(withNoonOnlyItem())
    renderCompare([...sharedItems, hotcakeItem])
    await screen.findByText('Only platform with your full basket: Noon Food')
    fireEvent.click(screen.getByRole('button', { name: 'Copy basket for Talabat' }))
    await screen.findByText('Copied')
    expect(writeText).toHaveBeenNthCalledWith(1, [
      "Restaurant: McDonald's",
      'Location: UAE / Dubai / Dubai Silicon Oasis',
      '1x 1 pc McPops',
      '1x 3 pcs Chicken Tenders',
      '1x 3 pcs Chicken Tenders Large Meal',
      'Not found on this platform: 3 Pcs Hotcake Meal With Banana',
    ].join('\n'))

    fireEvent.click(screen.getByRole('button', { name: 'Copy basket for Noon Food' }))
    await waitFor(() => expect(writeText).toHaveBeenCalledTimes(2))
    expect(writeText).toHaveBeenNthCalledWith(2, [
      "Restaurant: McDonald's",
      'Location: UAE / Dubai / Dubai Silicon Oasis',
      '1x 1 Pc Mcpops',
      '1x 3 Pcs Chicken Tenders',
      '1x 3 Pcs Chicken Tenders Large Meal',
      '1x 3 Pcs Hotcake Meal With Banana',
    ].join('\n'))
    expect(writeText.mock.calls.flat().join('\n')).not.toMatch(/AED|\$\d/)
  })

  it('falls back to selecting and copying text when clipboard writing fails', async () => {
    mockClipboard(vi.fn().mockRejectedValue(new Error('clipboard denied')))
    const execCommand = vi.fn(() => true)
    Object.defineProperty(document, 'execCommand', {
      configurable: true,
      value: execCommand,
    })
    mockApiPost.mockResolvedValue(realCompleteFixture)
    renderCompare()
    await screen.findByText('Same price on both')
    fireEvent.click(screen.getByRole('button', { name: 'Copy basket for Talabat' }))
    expect(await screen.findByText('Copied')).toBeInTheDocument()
    expect(execCommand).toHaveBeenCalledWith('copy')
  })

  it('shows real checkout validation evidence when present', async () => {
    const response = structuredClone(realCompleteFixture)
    response.platforms[0] = {
      ...response.platforms[0],
      checkout_validation_evidence_exists: true,
      checkout_validation_sample_count: 1,
    }
    mockApiPost.mockResolvedValue(response)
    renderCompare()
    expect(await screen.findByText('Checked against real checkout (1 sample).')).toBeInTheDocument()
  })

  it('prevents a double submit while a repeat comparison is being scheduled', async () => {
    mockApiPost.mockResolvedValue(realCompleteFixture)
    renderCompare()
    await screen.findByText('Same price on both')
    const compareAgain = screen.getByRole('button', { name: 'Compare again' })
    fireEvent.click(compareAgain)
    fireEvent.click(compareAgain)
    await waitFor(() => expect(mockApiPost).toHaveBeenCalledTimes(2))
    expect(mockApiPost).toHaveBeenCalledTimes(2)
  })

  it('ignores a stale response after basket contents change', async () => {
    mockApiPost.mockImplementation(async (_path, body) => {
      const requestItems = (body as { items: BasketItemRequest[] }).items
      if (requestItems.some((item) => item.name === 'Side')) return withExtraItem(realCompleteFixture)
      await new Promise((resolve) => window.setTimeout(resolve, 120))
      return { ...realCompleteFixture, restaurant: 'Stale response' }
    })
    renderCompare()
    await waitFor(() => expect(mockApiPost).toHaveBeenCalledTimes(1))
    fireEvent.click(screen.getByRole('button', { name: 'Add extra item' }))
    expect(screen.getByLabelText('Basket contents')).toHaveTextContent('Side')
    await new Promise((resolve) => window.setTimeout(resolve, 150))
    const knownTotals = screen.getAllByText('Known total')
    expect(knownTotals[0].parentElement).toHaveTextContent('AED 55.00')
    expect(screen.queryByText('Stale response')).not.toBeInTheDocument()
  })

  it('recompares only the response intersection without changing the basket', async () => {
    mockApiPost.mockResolvedValueOnce(withNoonOnlyItem())
    mockApiPost.mockResolvedValueOnce(realCompleteFixture)
    renderCompare([...sharedItems, hotcakeItem])
    await screen.findByText('Only platform with your full basket: Noon Food')
    fireEvent.click(screen.getByRole('button', { name: 'Compare only items available on both' }))
    await screen.findByText('Same price on both')
    const secondPayload = mockApiPost.mock.calls[1][1] as { items: BasketItemRequest[] }
    expect(secondPayload.items).toEqual(sharedItems)
    expect(screen.getByLabelText('Basket contents')).toHaveTextContent(hotcakeItem.name)
  })

  it('shows the empty-basket state without making an API request', async () => {
    renderCompare([])
    expect(screen.getByText('Your basket is empty.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to menu' })).toHaveAttribute('href', '/menu')
    expect(mockApiPost).not.toHaveBeenCalled()
  })
})
