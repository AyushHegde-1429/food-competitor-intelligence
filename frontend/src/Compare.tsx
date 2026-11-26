import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, apiPost } from './api/client'
import type {
  BasketComparisonBasis,
  BasketComparisonResponse,
  BasketCurrentAvailability,
  BasketFreshnessStatus,
  BasketItemRequest,
  BasketPlatformResult,
  BasketPlatformStatus,
  BasketTotalStatus,
  BasketTrustLevel,
  BasketWinnerReason,
  UnknownCostComponent,
} from './api/types'
import { useBasket, normalizeBasketName } from './store/BasketContext'
import { useSelection } from './store/SelectionContext'
import { relativeTime } from './utils'

function assertNever(value: never): never {
  throw new Error(`Unexpected comparison value: ${String(value)}`)
}

export function comparisonErrorMessage(status: number, detail?: string): string {
  if (status === 422) return 'Missing or invalid basket comparison parameters.'
  if (status === 404) return 'No valid menu data was found for this restaurant and location.'
  if (status === 400) return 'The location is ambiguous. Go back and choose a country and city.'
  return detail ? `Unable to compare basket: ${detail}` : 'Unable to compare basket.'
}

function platformStatusMessage(status: BasketPlatformStatus): string {
  switch (status) {
    case 'unavailable': return 'Platform data unavailable'
    case 'complete': return 'Your full basket is available'
    case 'partial': return 'Some requested items are missing'
    default: return assertNever(status)
  }
}

function availabilityMessage(status: BasketCurrentAvailability): string {
  switch (status) {
    case 'available': return 'Menu data available'
    case 'collection_failed': return 'The latest collection failed'
    case 'collection_partial': return 'The latest collection was partial'
    case 'no_data': return 'No menu data is available'
    case 'closed': return 'The restaurant was closed'
    case 'empty': return 'The latest collection returned an empty menu'
    case 'no_usable_items': return 'No usable menu items are available'
    default: return assertNever(status)
  }
}

function freshnessMessage(status: BasketFreshnessStatus): string {
  switch (status) {
    case 'fresh': return 'Fresh'
    case 'recent': return 'Recent'
    case 'aging': return 'Aging'
    case 'stale': return 'Stale'
    case null: return 'Freshness unavailable'
    default: return assertNever(status)
  }
}

function totalStatusMessage(status: BasketTotalStatus): string {
  switch (status) {
    case 'complete': return 'All cost components are available'
    case 'partial': return 'Some cost components are unavailable'
    case 'items_only': return 'Only item prices are available'
    case null: return 'No comparable total is available'
    default: return assertNever(status)
  }
}

function trustLevelLabel(level: BasketTrustLevel): string {
  switch (level) {
    case 'LOW': return 'Low'
    case 'MEDIUM': return 'Medium'
    case 'HIGH': return 'High'
    default: return assertNever(level)
  }
}

function costComponentLabel(component: UnknownCostComponent): string {
  switch (component) {
    case 'delivery_fee': return 'Delivery fee'
    case 'service_fee': return 'Service fee'
    case 'discount': return 'Discount'
    case 'tax': return 'Tax'
    default: return assertNever(component)
  }
}

function deliveryFeeLabel(status: BasketPlatformResult['delivery_fee_status']): string {
  switch (status) {
    case 'address_dependent': return 'Depends on your address'
    default: return assertNever(status)
  }
}

function comparisonBasisLabel(basis: BasketComparisonBasis): string {
  switch (basis) {
    case 'known_total': return 'Known total'
    case 'item_subtotal': return 'Items subtotal'
    case null: return 'No comparison'
    default: return assertNever(basis)
  }
}

function winnerReasonLabel(reason: BasketWinnerReason): string {
  switch (reason) {
    case 'Equal basket cost': return 'Same price on both'
    case 'Lower item subtotal': return 'Cheaper on items. Delivery depends on your address.'
    case 'Lower cost after delivery fee': return 'Cheaper on known costs, fees not included'
    case 'Lower cost after discount': return 'Cheaper on known costs, fees not included'
    case 'Lower known basket cost': return 'Cheaper on known costs, fees not included'
    case 'Only complete basket available': return 'Only platform with your full basket'
    case null: return 'No platform has your full basket'
    default: return assertNever(reason)
  }
}

function formatMoney(value: number | null): string {
  return value === null ? 'Not available' : `AED ${value.toFixed(2)}`
}

function platformWinnerMessage(response: BasketComparisonResponse): string {
  const completePlatforms = response.platforms.filter((platform) => platform.complete)
  if (completePlatforms.length === 0) return 'No platform has your full basket'
  if (completePlatforms.length === 1) {
    return `Only platform with your full basket: ${completePlatforms[0].platform}`
  }
  if (response.comparison.winner_reason === 'Equal basket cost') return 'Same price on both'
  if (response.comparison.comparison_basis === 'item_subtotal') {
    return 'Cheaper on items. Delivery depends on your address.'
  }
  if (response.comparison.comparison_basis === 'known_total') {
    return 'Cheaper on known costs. Delivery depends on your address.'
  }
  return winnerReasonLabel(response.comparison.winner_reason)
}

export function platformBasketCopyText(
  restaurant: string,
  country: string,
  city: string,
  location: string,
  platform: BasketPlatformResult,
): string {
  const lines = [
    `Restaurant: ${restaurant}`,
    `Location: ${country} / ${city} / ${location}`,
    ...platform.matched_items.flatMap((item) => (
      item.matched_name === null ? [] : [`${item.quantity}x ${item.matched_name}`]
    )),
  ]
  if (platform.missing_items.length > 0) {
    lines.push(`Not found on this platform: ${platform.missing_items.map((item) => item.requested_name).join(', ')}`)
  }
  return lines.join('\n')
}

async function copyText(text: string): Promise<void> {
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text)
      return
    } catch {
      // Fall back to the selectable-text copy path.
    }
  }

  const textarea = document.createElement('textarea')
  textarea.value = text
  textarea.setAttribute('readonly', '')
  textarea.style.position = 'fixed'
  textarea.style.opacity = '0'
  document.body.appendChild(textarea)
  textarea.select()
  let copied = false
  try {
    copied = document.execCommand('copy')
  } finally {
    textarea.remove()
  }
  if (!copied) throw new Error('Clipboard copy was rejected')
}

function comparisonPayload(
  restaurant: string,
  country: string,
  city: string,
  location: string,
  items: BasketItemRequest[],
) {
  return { restaurant, country, city, location, items }
}

function PlatformCard({
  platform,
  basis,
  winner,
  handoffUrl,
  restaurant,
  country,
  city,
  location,
  showEstimatedSubtotal,
}: {
  platform: BasketPlatformResult
  basis: BasketComparisonBasis
  winner: string | null
  handoffUrl: string | null
  restaurant: string
  country: string
  city: string
  location: string
  showEstimatedSubtotal: boolean
}) {
  const [copyState, setCopyState] = useState<'idle' | 'copied' | 'error'>('idle')
  const warning = platform.freshness_status === 'stale'
    || platform.freshness_status === 'aging'
    || platform.should_refresh
  const handoffDisabledReason = !platform.available
    ? 'This platform is unavailable.'
    : !handoffUrl ? 'No direct restaurant link is available.' : null
  const staleHandoffWarning = platform.freshness_status === 'stale'
    || platform.freshness_status === 'aging'

  return (
    <article
      className={`comparison-platform-card${platform.complete ? '' : ' incomplete'}`}
      aria-label={`${platform.platform} comparison`}
    >
      <header>
        <h2>{platform.platform}</h2>
        {platform.complete && winner === platform.platform ? <span className="winner-badge">Lowest comparable cost</span> : null}
      </header>
      <p className="platform-status">{platformStatusMessage(platform.status)}</p>
      <p>{availabilityMessage(platform.current_availability)}</p>
      <span className="freshness-badge">{platform.freshness_label ?? freshnessMessage(platform.freshness_status)}</span>
      <p>{platform.collected_at ? `Checked ${relativeTime(platform.collected_at)}` : 'Never checked'}</p>
      {warning ? <p className="warning">Prices may be outdated or need refreshing.</p> : null}
      <div className="handoff-actions">
        {handoffDisabledReason ? (
          <span>
            <button type="button" disabled>Open on {platform.platform}</button>
            <small>{handoffDisabledReason}</small>
          </span>
        ) : (
          <a href={handoffUrl ?? undefined} target="_blank" rel="noopener noreferrer">
            Open on {platform.platform}
          </a>
        )}
        <button
          type="button"
          onClick={() => {
            setCopyState('idle')
            void copyText(platformBasketCopyText(restaurant, country, city, location, platform))
              .then(() => setCopyState('copied'))
              .catch(() => setCopyState('error'))
          }}
        >
          Copy basket for {platform.platform}
        </button>
        {copyState === 'copied' ? <span role="status">Copied</span> : null}
        {copyState === 'error' ? (
          <span role="alert">Could not copy the basket. Check clipboard permissions and try again.</span>
        ) : null}
        {staleHandoffWarning ? (
          <p className="warning">
            Prices were checked {relativeTime(platform.collected_at)}. Confirm them on {platform.platform}.
          </p>
        ) : null}
      </div>

      <ul className="comparison-items">
        {platform.items.map((item, index) => (
          <li key={`${item.requested_name}-${index}`}>
            <strong>{item.matched_name ?? item.requested_name}</strong>
            <span>Quantity: {item.quantity}</span>
            <span>Unit price: {item.unit_price === null ? 'Price unavailable' : formatMoney(item.unit_price)}</span>
            <span>Line total: {item.line_total === null ? 'Price unavailable' : formatMoney(item.line_total)}</span>
          </li>
        ))}
      </ul>

      {platform.missing_items.length > 0 ? (
        <p className="missing-items">
          Missing: {platform.missing_items.map((item) => item.requested_name).join(', ')}
        </p>
      ) : null}

      <dl className="comparison-costs">
        <div>
          <dt>{platform.complete ? 'Items subtotal' : 'Partial, not comparable'}</dt>
          <dd>{formatMoney(platform.item_subtotal)}</dd>
        </div>
        <div><dt>Delivery fee</dt><dd>{deliveryFeeLabel(platform.delivery_fee_status)}</dd></div>
        <div>
          <dt>Service fee</dt>
          <dd>
            {platform.service_fee_estimate === null
              ? 'Not available'
              : `Estimated AED ${platform.service_fee_estimate.toFixed(2)} (rule observed ${platform.service_fee_basis.observed_on}, unverified)`}
          </dd>
          {platform.cash_handling_fee !== null
            ? <dd><small>{platform.cash_handling_fee_note}</small></dd>
            : null}
        </div>
        <div><dt>Discount</dt><dd>{formatMoney(platform.discount)}</dd></div>
        <div><dt>Tax</dt><dd>{formatMoney(platform.tax)}</dd></div>
      </dl>
      {showEstimatedSubtotal
        && platform.item_subtotal !== null
        && platform.service_fee_estimate !== null
        ? (
          <p className="comparison-total">
            <strong>Items + estimated service fee</strong>:
            {' '}AED {(platform.item_subtotal + platform.service_fee_estimate).toFixed(2)}
          </p>
        )
        : null}

      <details>
        <summary>Details</summary>
        <p>Comparison basis: {comparisonBasisLabel(basis)}.</p>
        <p>Total status: {totalStatusMessage(platform.total_status)}.</p>
        <p>Confidence: {platform.confidence}; trust level: {trustLevelLabel(platform.trust_confidence_level)}.</p>
        <p>Confidence reasons: {platform.confidence_reasons.length ? platform.confidence_reasons.join(', ') : 'None reported'}.</p>
        <p>
          Unknown cost components:{' '}
          {platform.unknown_cost_components.length
            ? platform.unknown_cost_components.map(costComponentLabel).join(', ')
            : 'None'}
        </p>
        {platform.checkout_validation_evidence_exists
          ? <p>Checked against real checkout ({platform.checkout_validation_sample_count} {platform.checkout_validation_sample_count === 1 ? 'sample' : 'samples'}).</p>
          : <p>Not yet checked against a real checkout.</p>}
      </details>
    </article>
  )
}

export function Compare() {
  const { selection } = useSelection()
  const { items } = useBasket()
  const [response, setResponse] = useState<BasketComparisonResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [retryCount, setRetryCount] = useState(0)
  const [comparisonOnlyItems, setComparisonOnlyItems] = useState<{
    basketKey: string
    items: BasketItemRequest[]
  } | null>(null)
  const inFlight = useRef<AbortController | null>(null)
  const requestId = useRef(0)
  const loadingRef = useRef(false)
  const scheduledRef = useRef(false)

  const basketItems = useMemo(
    () => items.map(({ name, quantity }) => ({ name, quantity })),
    [items],
  )
  const basketKey = JSON.stringify([
    selection.country,
    selection.city,
    selection.location,
    selection.restaurantId,
    basketItems,
  ])
  const activeItems = comparisonOnlyItems?.basketKey === basketKey
    ? comparisonOnlyItems.items
    : basketItems
  const validSelection = Boolean(
    selection.country && selection.city && selection.location && selection.restaurantId,
  )
  const payload = validSelection && activeItems.length > 0
    ? comparisonPayload(
      selection.restaurantId,
      selection.country,
      selection.city,
      selection.location,
      activeItems,
    )
    : null
  const payloadKey = payload ? JSON.stringify(payload) : ''

  useEffect(() => {
    if (!payload) return
    const controller = new AbortController()
    const currentRequestId = ++requestId.current
    inFlight.current = controller
    scheduledRef.current = false
    loadingRef.current = true
    setLoading(true)
    setError(null)

    void apiPost<BasketComparisonResponse, typeof payload>('/cart/compare', payload, { signal: controller.signal })
      .then((result) => {
        if (!controller.signal.aborted && requestId.current === currentRequestId) setResponse(result)
      })
      .catch((caught: unknown) => {
        if (controller.signal.aborted || requestId.current !== currentRequestId) return
        if (caught instanceof ApiError) setError(comparisonErrorMessage(caught.status, caught.detail))
        else setError('Network failure. Check that the Cartly backend is running and try again.')
      })
      .finally(() => {
        if (requestId.current !== currentRequestId) return
        loadingRef.current = false
        inFlight.current = null
        setLoading(false)
      })

    return () => {
      controller.abort()
      if (inFlight.current === controller) inFlight.current = null
      if (requestId.current === currentRequestId) loadingRef.current = false
    }
  }, [payloadKey, retryCount])

  const requestAgain = (requestItems: BasketItemRequest[]) => {
    if (loadingRef.current || scheduledRef.current || !validSelection) return
    scheduledRef.current = true
    setComparisonOnlyItems({ basketKey, items: requestItems })
    setRetryCount((count) => count + 1)
  }

  if (items.length === 0) {
    return (
      <main>
        <header>
          <p className="eyebrow">Cartly</p>
          <h1>Compare basket</h1>
        </header>
        <p className="empty-state">Your basket is empty.</p>
        <Link to="/menu">Back to menu</Link>
      </main>
    )
  }

  if (!validSelection) {
    return (
      <main>
        <header><p className="eyebrow">Cartly</p><h1>Compare basket</h1></header>
        <div className="error-panel" role="alert">Select a location and restaurant before comparing your basket.</div>
        <Link to="/menu">Back to menu</Link>
      </main>
    )
  }

  const missingNames = new Set(
    response?.platforms.flatMap((platform) => platform.missing_items.map((item) => normalizeBasketName(item.requested_name))) ?? [],
  )
  const sharedItems = activeItems.filter((item) => !missingNames.has(normalizeBasketName(item.name)))
  const hasMissingItems = response?.platforms.some((platform) => platform.missing_items.length > 0) ?? false
  const showSharedItemsButton = Boolean(response && hasMissingItems && response.platforms.length >= 2 && sharedItems.length > 0)
  const collectedAt = response?.platforms
    .map((platform) => platform.collected_at)
    .filter((value): value is string => value !== null)
    .sort((a, b) => new Date(b).getTime() - new Date(a).getTime())[0] ?? null
  const message = response ? platformWinnerMessage(response) : ''
  const showEstimatedSubtotal = Boolean(
    response
    && response.platforms.length > 0
    && response.platforms.every((platform) => (
      platform.complete && platform.service_fee_estimate !== null
    )),
  )

  return (
    <main>
      <header>
        <p className="eyebrow">Cartly</p>
        <h1>Basket comparison</h1>
        <p>{selection.restaurantId} · {selection.country} / {selection.city} / {selection.location}</p>
        <nav className="page-links">
          <Link to={`/menu?${new URLSearchParams({
            country: selection.country,
            city: selection.city,
            location: selection.location,
            restaurant_id: selection.restaurantId,
          })}`}>Back to menu</Link>
        </nav>
      </header>

      {loading ? <p role="status">Comparing your basket…</p> : null}
      {error ? (
        <div className="error-panel" role="alert">
          <p>{error}</p>
          <button type="button" onClick={() => requestAgain(activeItems)}>Retry</button>
        </div>
      ) : null}

      {!loading && !error && response ? (
        <>
          <section className="winner-banner" aria-label="Comparison result">
            <h2>{message}</h2>
            {response.comparison.savings !== null ? (
              <p>
                Savings: {formatMoney(response.comparison.savings)}
                {response.comparison.comparison_basis === 'known_total'
                  ? ' on known costs only; delivery depends on your address.'
                  : response.comparison.comparison_basis === 'item_subtotal'
                    ? ' on item prices only; delivery depends on your address.'
                    : '.'}
              </p>
            ) : null}
          </section>

          <section className="comparison-platform-grid" aria-label="Platform comparisons">
            {response.platforms.map((platform) => (
              <PlatformCard
                key={platform.platform}
                platform={platform}
                basis={response.comparison.comparison_basis}
                winner={response.comparison.winner_reason === 'Equal basket cost'
                  ? null
                  : response.comparison.cheapest_platform}
                handoffUrl={selection.handoffUrls[platform.platform] ?? null}
                restaurant={selection.restaurantId}
                country={selection.country}
                city={selection.city}
                location={selection.location}
                showEstimatedSubtotal={showEstimatedSubtotal}
              />
            ))}
          </section>

          {response.trust ? (
            <details className="overall-trust">
              <summary>Overall comparison trust: {trustLevelLabel(response.trust.confidence_level)}</summary>
              <p>{response.trust.confidence_reasons.join(', ') || 'No trust warnings reported.'}</p>
            </details>
          ) : null}

          {showSharedItemsButton ? (
            <button type="button" disabled={loading} onClick={() => requestAgain(sharedItems)}>
              Compare only items available on both
            </button>
          ) : null}
          <button type="button" className="secondary-button" disabled={loading} onClick={() => requestAgain(activeItems)}>
            Compare again
          </button>
          <footer className="comparison-footer">
            Estimated from menu data collected {collectedAt ? relativeTime(collectedAt) : 'at an unknown time'}.
            {' '}Final prices are confirmed on the platform at checkout.
          </footer>
        </>
      ) : null}
    </main>
  )
}

export default Compare
