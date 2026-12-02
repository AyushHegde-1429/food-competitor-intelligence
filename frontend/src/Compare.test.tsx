import { useEffect, useRef } from 'react'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Compare, { comparisonErrorMessage } from './Compare'
import bothCompleteResponseJson from './test/fixtures/both-complete.json?raw'
import neitherPlatformResponseJson from './test/fixtures/neither-platform.json?raw'
import noonOnlyExtraResponseJson from './test/fixtures/noon-only-extra.json?raw'
import { apiPost, ApiError } from './api/client'
import type {
  BasketComparisonSummary,
  BasketComparisonResponse,
  BasketComponentScores,
  BasketItemRequest,
  BasketItemReason,
  BasketItemResult,
  BasketPlatformResult,
  BasketServiceFeeBasis,
  BasketTrustSummary,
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
const realCompleteFixture = JSON.parse(bothCompleteResponseJson) as BasketComparisonResponse
const realNoonOnlyExtraFixture = JSON.parse(noonOnlyExtraResponseJson) as BasketComparisonResponse
const realNeitherPlatformFixture = JSON.parse(neitherPlatformResponseJson) as BasketComparisonResponse
const sharedItems = realCompleteFixture.items
const additionalItems = realNoonOnlyExtraFixture.items.filter(
  (item) => !sharedItems.some((shared) => shared.name === item.name),
)
if (additionalItems.length !== 1) throw new Error('Expected exactly one Noon-only fixture item')
const [hotcakeItem] = additionalItems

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
    reason: null,
    availability_note: null,
  }
}

function withPartialCaptureReason(reason: BasketItemReason): BasketComparisonResponse {
  const response = structuredClone(realCompleteFixture)
  const platform = response.platforms[0]
  const requestedName = reason === 'rejected_price' ? 'Rejected Bowl' : 'Not Captured Bowl'
  const item: BasketItemResult = {
    ...itemResult(requestedName, null, null),
    reason,
    availability_note: reason === 'rejected_price'
      ? 'Price was rejected during collection'
      : 'Not found in an incomplete capture',
  }
  platform.status = 'partial'
  platform.completeness_status = 'partial'
  platform.items = [item]
  platform.matched_items = []
  platform.missing_items = [item]
  platform.complete = false
  platform.confidence = 'low'
  platform.score_confidence = 'low'
  platform.confidence_reasons = [...new Set([
    ...platform.confidence_reasons,
    'snapshot_partial_capture',
  ])]
  return response
}

function withUnavailablePlatform(): BasketComparisonResponse {
  const response = structuredClone(realCompleteFixture)
  const unavailable = response.platforms[1]
  unavailable.available = false
  unavailable.status = 'unavailable'
  unavailable.current_availability = 'collection_failed'
  unavailable.latest_collection_status = 'failed'
  unavailable.snapshot_id = null
  unavailable.snapshot_location = null
  unavailable.collected_at = null
  unavailable.age_minutes = null
  unavailable.freshness_status = null
  unavailable.freshness_label = null
  unavailable.items = sharedItems.map((item) => itemResult(item.name, null, null))
  unavailable.matched_items = []
  unavailable.missing_items = unavailable.items
  unavailable.item_subtotal = null
  unavailable.delivery_fee = null
  unavailable.service_fee = null
  unavailable.service_fee_estimate = null
  unavailable.discount = null
  unavailable.tax = null
  unavailable.known_total = null
  unavailable.estimated_total = null
  unavailable.total_status = null
  unavailable.complete = false
  unavailable.cartly_score = null
  unavailable.score_band = 'unavailable'
  unavailable.component_scores = {
    price: null,
    completeness: null,
    freshness: null,
    rating: null,
    eta: null,
    fee_transparency: null,
  }
  unavailable.score_reasons = []
  unavailable.confidence_reasons = []
  unavailable.unknown_cost_components = []
  return response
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
      <button type="button" onClick={() => addItem(hotcakeItem.name)}>Add Noon-only item</button>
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

const responseFields = [
  'restaurant', 'country', 'city', 'location', 'items', 'requested_items', 'platforms',
  'cheapest_platform', 'best_overall_platform', 'best_deal_platform', 'savings',
  'comparison', 'trust',
] as const satisfies readonly (keyof BasketComparisonResponse)[]
const requestItemFields = ['name', 'quantity'] as const satisfies readonly (keyof BasketItemRequest)[]
const itemResultFields = [
  'requested_name', 'matched_name', 'quantity', 'unit_price', 'line_total', 'available',
  'reason', 'availability_note',
] as const satisfies readonly (keyof BasketItemResult)[]
const comparisonFields = [
  'cheapest_platform', 'best_overall_platform', 'best_deal_platform', 'savings',
  'savings_percentage', 'comparison_basis', 'winner_reason', 'winner_confidence',
] as const satisfies readonly (keyof BasketComparisonSummary)[]
const platformFields = [
  'platform', 'available', 'status', 'completeness_status', 'current_availability', 'latest_collection_status',
  'snapshot_id', 'snapshot_location', 'collected_at', 'age_minutes', 'freshness_status',
  'freshness_label', 'should_refresh', 'items', 'matched_items', 'missing_items',
  'item_subtotal', 'delivery_fee', 'delivery_fee_status', 'service_fee',
  'service_fee_estimate', 'service_fee_basis', 'items_plus_service_fee_estimate',
  'items_plus_service_fee_estimate_basis', 'cash_handling_fee',
  'cash_handling_fee_note', 'discount', 'tax', 'known_total',
  'estimated_total', 'total_status', 'complete', 'confidence', 'cartly_score', 'score_band',
  'component_scores', 'score_reasons', 'score_confidence', 'trust_confidence_level',
  'confidence_reasons', 'unknown_cost_components', 'checkout_validation_evidence_exists',
  'checkout_validation_sample_count',
] as const satisfies readonly (keyof BasketPlatformResult)[]
const serviceFeeBasisFields = [
  'rule', 'rate', 'minimum', 'maximum', 'source', 'observed_on', 'verified',
  'verification_status', 'assumes_prepaid',
] as const satisfies readonly (keyof BasketServiceFeeBasis)[]
const componentScoreFields = [
  'price', 'completeness', 'freshness', 'rating', 'eta', 'fee_transparency',
] as const satisfies readonly (keyof BasketComponentScores)[]
const trustFields = [
  'confidence_level', 'confidence_reasons', 'freshness_by_platform',
  'unknown_cost_components_by_platform', 'checkout_validation_evidence_exists',
  'checkout_validation_samples_by_platform', 'high_confidence_validation_minimum',
] as const satisfies readonly (keyof BasketTrustSummary)[]

type CoversKeys<T, Keys extends readonly (keyof T)[]> =
  Exclude<keyof T, Keys[number]> extends never ? true : false
const responseKeysCoverType: CoversKeys<BasketComparisonResponse, typeof responseFields> = true
const requestItemKeysCoverType: CoversKeys<BasketItemRequest, typeof requestItemFields> = true
const itemResultKeysCoverType: CoversKeys<BasketItemResult, typeof itemResultFields> = true
const comparisonKeysCoverType: CoversKeys<BasketComparisonSummary, typeof comparisonFields> = true
const platformKeysCoverType: CoversKeys<BasketPlatformResult, typeof platformFields> = true
const serviceFeeBasisKeysCoverType: CoversKeys<BasketServiceFeeBasis, typeof serviceFeeBasisFields> = true
const componentScoreKeysCoverType: CoversKeys<BasketComponentScores, typeof componentScoreFields> = true
const trustKeysCoverType: CoversKeys<BasketTrustSummary, typeof trustFields> = true

function expectExactFields(value: object, fields: readonly string[]) {
  expect(Object.keys(value).sort()).toEqual([...fields].sort())
}

function expectFixtureFields(response: BasketComparisonResponse) {
  expectExactFields(response, responseFields)
  expectExactFields(response.comparison, comparisonFields)
  for (const item of [...response.items, ...response.requested_items]) {
    expectExactFields(item, requestItemFields)
  }
  for (const platform of response.platforms) {
    expectExactFields(platform, platformFields)
    expectExactFields(platform.service_fee_basis, serviceFeeBasisFields)
    expectExactFields(platform.component_scores, componentScoreFields)
    for (const item of [...platform.items, ...platform.matched_items, ...platform.missing_items]) {
      expectExactFields(item, itemResultFields)
    }
  }
  if (response.trust) expectExactFields(response.trust, trustFields)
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
    await screen.findByText('Same price on items')
    expect(mockApiPost).toHaveBeenCalledTimes(2)
  })

  it('shows network failure with retry', async () => {
    mockApiPost.mockRejectedValueOnce(new Error('offline'))
    mockApiPost.mockResolvedValueOnce(realCompleteFixture)
    const { container } = renderCompare()
    expect(await screen.findByText(/Network failure/)).toBeInTheDocument()
    expect(screen.getByText("Prices couldn't load")).toBeInTheDocument()
    expect(container.querySelector('.ui-error-icon')).toHaveTextContent('!')
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    await screen.findByText('Same price on items')
  })

  it('shows the checking-item-prices skeleton while a comparison is pending', async () => {
    mockApiPost.mockReturnValue(new Promise<BasketComparisonResponse>(() => {}))
    const { container } = renderCompare()
    const loading = await screen.findByRole('status', { name: 'Checking item prices' })
    expect(loading).toHaveTextContent('Checking item prices...')
    expect(container.querySelectorAll('.comparison-loading__card')).toHaveLength(2)
    expect(container.querySelectorAll('.comparison-loading__card .ui-skeleton').length).toBeGreaterThanOrEqual(8)
  })
})

describe('comparison results', () => {
  it.each([
    ['both-complete', realCompleteFixture],
    ['noon-only-extra', realNoonOnlyExtraFixture],
    ['neither-platform', realNeitherPlatformFixture],
  ])('keeps every %s response field represented in the TypeScript contracts', (_name, fixture) => {
    expect([
      responseKeysCoverType,
      requestItemKeysCoverType,
      itemResultKeysCoverType,
      comparisonKeysCoverType,
      platformKeysCoverType,
      serviceFeeBasisKeysCoverType,
      componentScoreKeysCoverType,
      trustKeysCoverType,
    ]).toEqual([true, true, true, true, true, true, true, true])
    expectFixtureFields(fixture)
  })

  it('renders the complete-vs-complete real response and equal-cost banner', async () => {
    mockApiPost.mockResolvedValue(realCompleteFixture)
    renderCompare()
    expect(await screen.findByText('Same price on items')).toBeInTheDocument()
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
    expect(screen.getByRole('link', { name: 'View price breakdown' })).toHaveAttribute('href', '/breakdown')
    expect(screen.queryByText(/Savings:/)).not.toBeInTheDocument()
    expect(screen.queryByText('Cheaper on items')).not.toBeInTheDocument()
    expect(screen.getByText(/Estimated from menu data collected/)).toHaveTextContent(
      'Final prices are confirmed on the platform at checkout.',
    )
    expect(screen.queryByText(/Cartly Score/i)).not.toBeInTheDocument()
  })

  it('shows one incomplete platform as muted, lists missing items, and does not badge it', async () => {
    mockApiPost.mockResolvedValue(realNoonOnlyExtraFixture)
    renderCompare([...sharedItems, hotcakeItem])
    expect(await screen.findByText('Not a full match')).toBeInTheDocument()
    expect(screen.getByText('Missing: 3 Pcs Hotcake Meal With Banana')).toBeInTheDocument()
    expect(screen.getByText('Partial, not comparable').parentElement).toHaveTextContent('AED 52.00')
    expect(screen.getByRole('article', { name: 'Talabat comparison' })).toHaveClass('incomplete')
    expect(screen.getByRole('article', { name: 'Talabat comparison' })).not.toHaveTextContent('Cheaper on items')
    expect(screen.queryByText('Cheaper on items')).not.toBeInTheDocument()
    expect(screen.queryByText(/Items \+ estimated service fee/)).not.toBeInTheDocument()
  })

  it('shows no complete-platform winner when every platform is incomplete', async () => {
    mockApiPost.mockResolvedValue(realNeitherPlatformFixture)
    renderCompare(realNeitherPlatformFixture.items)
    expect(await screen.findByText('No platform has your full basket')).toBeInTheDocument()
    expect(screen.queryByText(/Savings:/)).not.toBeInTheDocument()
    expect(screen.queryByText('Cheaper on items')).not.toBeInTheDocument()
  })

  it.each([
    ['rejected_price', 'Price unavailable for this item'],
    ['not_found_in_incomplete_capture', 'Not found. This menu was only partly captured.'],
  ] as const)('shows the %s reason and partial-capture note', async (reason, message) => {
    mockApiPost.mockResolvedValue(withPartialCaptureReason(reason))
    renderCompare()

    expect(await screen.findByText('Not a full match')).toBeInTheDocument()
    const card = screen.getByRole('article', { name: 'Talabat comparison' })
    expect(within(card).getByRole('note')).toHaveTextContent('This menu was only partly captured')
    expect(within(card).getByText(message)).toBeInTheDocument()
    expect(within(card).queryByText('Cheaper on items')).not.toBeInTheDocument()
  })

  it('uses a hand-written unavailable-platform case only for that unavailable state', async () => {
    mockApiPost.mockResolvedValue(withUnavailablePlatform())
    renderCompare()
    expect(await screen.findByText('Not a full match')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Open on Noon Food' })).toBeDisabled()
    expect(screen.getByText('This platform is unavailable.')).toBeInTheDocument()
    expect(screen.queryByText('Cheaper on items')).not.toBeInTheDocument()
  })

  it('shows the exact fees as unavailable instead of treating nulls as zero', async () => {
    mockApiPost.mockResolvedValue(realCompleteFixture)
    renderCompare()
    await screen.findByText('Same price on items')
    expect(screen.getAllByText('Not available').length).toBeGreaterThanOrEqual(4)
    expect(screen.getAllByText('Unknown cost components: Delivery fee, Service fee, Discount, Tax')).toHaveLength(2)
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
    expect(await screen.findByText('Cheaper on items. Delivery depends on your address.')).toBeInTheDocument()
    expect(screen.getAllByText('Items subtotal').length).toBeGreaterThan(0)
    expect(screen.queryByText(/Estimated total/i)).not.toBeInTheDocument()
  })

  it('labels address-dependent delivery and unverified service estimates without a final total', async () => {
    mockApiPost.mockResolvedValue(realCompleteFixture)
    renderCompare()
    await screen.findByText('Same price on items')
    expect(screen.getAllByText('Depends on your address')).toHaveLength(2)
    expect(screen.getAllByText('Estimated AED 2.60 (rule observed 2026-11-26, unverified)')).toHaveLength(2)
    expect(screen.getByText(
      'AED 2.00 applies only to cash payments and is excluded from totals and estimates.',
    )).toBeInTheDocument()
    expect(screen.queryByText('Items + estimated service fee')).not.toBeInTheDocument()
    expect(screen.queryByText('AED 54.60')).not.toBeInTheDocument()
    expect(screen.queryByText(/Known total|Estimated total/i)).not.toBeInTheDocument()
  })

  it('warns when snapshots are stale or need refreshing and explains validation evidence', async () => {
    mockApiPost.mockResolvedValue(realCompleteFixture)
    renderCompare()
    expect(await screen.findAllByText('Stale')).toHaveLength(2)
    expect(screen.getByText('Prices need a refresh')).toBeInTheDocument()
    expect(screen.getByText(/Talabat: Checked .* ago/)).toBeInTheDocument()
    expect(screen.getAllByText(/^Checked .* ago$/)).toHaveLength(2)
    expect(screen.getAllByText('Not yet checked against a real checkout.')).toHaveLength(2)
  })

  it('renders safe direct handoff links for each platform', async () => {
    mockApiPost.mockResolvedValue(realCompleteFixture)
    renderCompare()
    await screen.findByText('Same price on items')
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
    const response = withUnavailablePlatform()
    mockApiPost.mockResolvedValue(response)
    renderCompare(undefined, { Talabat: defaultHandoffUrls.Talabat, 'Noon Food': null })
    await screen.findByText('Not a full match')
    expect(screen.getByRole('link', { name: 'Open on Talabat' })).toHaveAttribute(
      'href',
      defaultHandoffUrls.Talabat,
    )
    expect(screen.getByText('This platform is unavailable.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Open on Noon Food' })).toBeDisabled()
    expect(screen.queryByRole('link', { name: 'Open on Talabat' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Open on Noon Food' })).not.toBeInTheDocument()
  })

  it('copies platform-specific matched names and missing items without prices', async () => {
    const writeText = mockClipboard()
    mockApiPost.mockResolvedValue(realNoonOnlyExtraFixture)
    renderCompare([...sharedItems, hotcakeItem])
    await screen.findByText('Not a full match')
    fireEvent.click(screen.getByRole('button', { name: 'Copy basket for Talabat' }))
    await screen.findByText('Copied')
    expect(writeText).toHaveBeenNthCalledWith(1, [
      "Restaurant: McDonald's",
      'Location: UAE · Dubai · Dubai Silicon Oasis',
      '1x 1 pc McPops',
      '1x 3 pcs Chicken Tenders',
      '1x 3 pcs Chicken Tenders Large Meal',
      'Not found on this platform: 3 Pcs Hotcake Meal With Banana',
    ].join('\n'))

    fireEvent.click(screen.getByRole('button', { name: 'Copy basket for Noon Food' }))
    await waitFor(() => expect(writeText).toHaveBeenCalledTimes(2))
    expect(writeText).toHaveBeenNthCalledWith(2, [
      "Restaurant: McDonald's",
      'Location: UAE · Dubai · Dubai Silicon Oasis',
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
    await screen.findByText('Same price on items')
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
    await screen.findByText('Same price on items')
    const compareAgain = screen.getByRole('button', { name: 'Compare again' })
    fireEvent.click(compareAgain)
    fireEvent.click(compareAgain)
    await waitFor(() => expect(mockApiPost).toHaveBeenCalledTimes(2))
    expect(mockApiPost).toHaveBeenCalledTimes(2)
  })

  it('ignores a stale response after basket contents change', async () => {
    mockApiPost.mockImplementation(async (_path, body) => {
      const requestItems = (body as { items: BasketItemRequest[] }).items
      if (requestItems.some((item) => item.name === hotcakeItem.name)) return realNoonOnlyExtraFixture
      await new Promise((resolve) => window.setTimeout(resolve, 120))
      return realCompleteFixture
    })
    renderCompare()
    await waitFor(() => expect(mockApiPost).toHaveBeenCalledTimes(1))
    fireEvent.click(screen.getByRole('button', { name: 'Add Noon-only item' }))
    expect(screen.getByLabelText('Basket contents')).toHaveTextContent(hotcakeItem.name)
    await new Promise((resolve) => window.setTimeout(resolve, 150))
    expect(screen.getByText(`Missing: ${hotcakeItem.name}`)).toBeInTheDocument()
    expect(screen.getByText(`Missing: ${hotcakeItem.name}`).closest('article'))
      .toHaveAttribute('aria-label', 'Talabat comparison')
    expect(screen.getByText('Not a full match')).toBeInTheDocument()
  })

  it('recompares only the response intersection without changing the basket', async () => {
    mockApiPost.mockResolvedValueOnce(realNoonOnlyExtraFixture)
    mockApiPost.mockResolvedValueOnce(realCompleteFixture)
    renderCompare([...sharedItems, hotcakeItem])
    await screen.findByText('Not a full match')
    fireEvent.click(screen.getByRole('button', { name: 'Compare only items available on both' }))
    await screen.findByText('Same price on items')
    const secondPayload = mockApiPost.mock.calls[1][1] as { items: BasketItemRequest[] }
    expect(secondPayload.items).toEqual(sharedItems)
    expect(screen.getByLabelText('Basket contents')).toHaveTextContent(hotcakeItem.name)
  })

  it('shows the empty-basket state without making an API request', async () => {
    renderCompare([])
    expect(screen.getByRole('heading', { name: 'Your basket is waiting' })).toBeInTheDocument()
    expect(screen.getByText('0 items in your basket')).toBeInTheDocument()
    expect(screen.getAllByRole('listitem')).toHaveLength(3)
    expect(screen.getByRole('link', { name: 'Start exploring' })).toHaveAttribute('href', '/')
    expect(mockApiPost).not.toHaveBeenCalled()
  })
})
