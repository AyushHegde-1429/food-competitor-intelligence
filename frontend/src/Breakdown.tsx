import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, apiPost } from './api/client'
import type { BasketComparisonResponse, BasketItemRequest, BasketPlatformResult } from './api/types'
import { comparisonErrorMessage } from './Compare'
import { PlatformMark } from './components/PlatformMark'
import { useBasket } from './store/BasketContext'
import { useSelection } from './store/SelectionContext'
import { relativeTime } from './utils'

function formatMoney(value: number | null): string {
  return value === null ? 'Not available' : `AED ${value.toFixed(2)}`
}

function missingItemReason(reason: BasketPlatformResult['items'][number]['reason']): string | null {
  if (reason === 'rejected_price') return 'Price unavailable for this item'
  if (reason === 'not_found_in_incomplete_capture') {
    return 'Not found. This menu was only partly captured.'
  }
  return null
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

function PlatformBreakdown({ platform, labelledBy }: { platform: BasketPlatformResult; labelledBy: string }) {
  return (
    <section
      id="breakdown-panel"
      className={`breakdown-panel${platform.complete ? '' : ' incomplete'}`}
      role="tabpanel"
      aria-label={`${platform.platform} price breakdown`}
      aria-labelledby={labelledBy}
    >
      <header className="breakdown-panel__header">
        <PlatformMark platform={platform.platform} size="md" />
        <div>
          <strong>{platform.complete ? 'Full basket matched' : 'Partial, not comparable'}</strong>
          <p>
            {platform.collected_at
              ? `Menu data checked ${relativeTime(platform.collected_at)}`
              : 'Menu data has not been collected'}
          </p>
          {platform.completeness_status === 'partial' ? (
            <p className="partial-capture-note" role="note">This menu was only partly captured</p>
          ) : null}
        </div>
      </header>

      {platform.missing_items.length > 0 ? (
        <p className="missing-items">
          Missing: {platform.missing_items.map((item) => item.requested_name).join(', ')}
        </p>
      ) : null}

      <ul className="breakdown-items">
        {platform.items.map((item, index) => (
          <li key={`${item.requested_name}-${index}`}>
            <span>{item.quantity} × {item.matched_name ?? item.requested_name}</span>
            <strong>{item.line_total === null ? 'Price unavailable' : formatMoney(item.line_total)}</strong>
            {missingItemReason(item.reason) ? (
              <small className="missing-item-reason">{missingItemReason(item.reason)}</small>
            ) : null}
          </li>
        ))}
      </ul>

      <dl className="breakdown-costs">
        <div>
          <dt>Items subtotal</dt>
          <dd>{formatMoney(platform.item_subtotal)}</dd>
        </div>
        <div>
          <dt>Estimated service fee</dt>
          <dd>
            {platform.service_fee_estimate === null
              ? 'Not available'
              : `AED ${platform.service_fee_estimate.toFixed(2)}`}
          </dd>
          <p className="breakdown-costs__note">
            {platform.service_fee_estimate === null
              ? 'No estimate is available from the API.'
              : `Unverified · ${platform.service_fee_basis.rule} · ${platform.service_fee_basis.source}${platform.service_fee_basis.assumes_prepaid ? ' · assumes prepaid' : ''}`}
          </p>
        </div>
        <div>
          <dt>Delivery fee</dt>
          <dd>Depends on your address</dd>
          <p className="breakdown-costs__note">The delivery amount is address-dependent and is not included here.</p>
        </div>
        <div>
          <dt>Cash handling fee</dt>
          <dd>{platform.cash_handling_fee === null ? 'Not available' : formatMoney(platform.cash_handling_fee)}</dd>
          <p className="breakdown-costs__note">{platform.cash_handling_fee_note}</p>
        </div>
        <div>
          <dt>Discount</dt>
          <dd>{formatMoney(platform.discount)}</dd>
        </div>
        <div>
          <dt>Tax</dt>
          <dd>{platform.tax === null ? 'Not available' : formatMoney(platform.tax)}</dd>
        </div>
        <div className="breakdown-costs__last">
          <dt>Items + estimated service fee (excludes delivery and tax)</dt>
          <dd>{formatMoney(platform.items_plus_service_fee_estimate)}</dd>
          <p className="breakdown-costs__note">
            {platform.items_plus_service_fee_estimate_basis}
          </p>
        </div>
      </dl>
      <p className="breakdown-disclaimer">
        This is not a final checkout amount. Confirm prices on the platform at checkout.
      </p>
    </section>
  )
}

export function Breakdown() {
  const { selection } = useSelection()
  const { items } = useBasket()
  const [response, setResponse] = useState<BasketComparisonResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [activePlatform, setActivePlatform] = useState<string | null>(null)
  const [retryCount, setRetryCount] = useState(0)
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([])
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
  const validSelection = Boolean(
    selection.country && selection.city && selection.location && selection.restaurantId,
  )

  useEffect(() => {
    if (!validSelection || basketItems.length === 0) {
      setResponse(null)
      setError(null)
      setLoading(false)
      return
    }

    const controller = new AbortController()
    setLoading(true)
    setError(null)
    const payload = comparisonPayload(
      selection.restaurantId,
      selection.country,
      selection.city,
      selection.location,
      basketItems,
    )
    void apiPost<BasketComparisonResponse, typeof payload>('/cart/compare', payload, { signal: controller.signal })
      .then((result) => {
        if (!controller.signal.aborted) setResponse(result)
      })
      .catch((caught: unknown) => {
        if (controller.signal.aborted) return
        if (caught instanceof ApiError) setError(comparisonErrorMessage(caught.status, caught.detail))
        else setError('Network failure. Check that the Cartly backend is running and try again.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })

    return () => controller.abort()
  }, [basketKey, basketItems, retryCount, selection.country, selection.city, selection.location, selection.restaurantId, validSelection])

  if (items.length === 0) {
    return (
      <main className="breakdown-page">
        <header>
          <p className="eyebrow">Cartly</p>
          <h1>Price breakdown</h1>
        </header>
        <p className="empty-state">Your basket is empty.</p>
        <Link to="/menu">Back to menu</Link>
      </main>
    )
  }

  if (!validSelection) {
    return (
      <main className="breakdown-page">
        <header><p className="eyebrow">Cartly</p><h1>Price breakdown</h1></header>
        <div className="error-panel" role="alert">Select a location and restaurant before viewing the breakdown.</div>
        <Link to="/compare">Back to compare</Link>
      </main>
    )
  }

  const platforms = response?.platforms ?? []
  const active = platforms.find((platform) => platform.platform === activePlatform) ?? platforms[0]
  const activeIndex = active ? platforms.indexOf(active) : -1

  return (
    <main className="breakdown-page">
      <header>
        <p className="eyebrow">Cartly</p>
        <h1>Price breakdown</h1>
        <p>{selection.restaurantId} · {selection.country} · {selection.city} · {selection.location}</p>
        <Link to="/compare">Back to comparison</Link>
      </header>

      {loading ? <p role="status">Loading price breakdown…</p> : null}
      {error ? (
        <div className="error-panel" role="alert">
          <p>{error}</p>
          <button type="button" onClick={() => setRetryCount((count) => count + 1)}>Retry</button>
        </div>
      ) : null}
      {!loading && !error && platforms.length === 0 ? (
        <p className="empty-state">No platform price breakdown is available for this basket.</p>
      ) : null}
      {!loading && !error && platforms.length > 0 ? (
        <>
          <div className="breakdown-tabs" role="tablist" aria-label="Choose platform">
            {platforms.map((platform, index) => (
              <button
                key={platform.platform}
                ref={(element) => { tabRefs.current[index] = element }}
                id={`breakdown-tab-${index}`}
                type="button"
                role="tab"
                aria-label={platform.platform}
                aria-selected={platform.platform === (active?.platform ?? platforms[0].platform)}
                aria-controls="breakdown-panel"
                tabIndex={platform.platform === (active?.platform ?? platforms[0].platform) ? 0 : -1}
                onClick={() => setActivePlatform(platform.platform)}
                onKeyDown={(event) => {
                  if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
                  event.preventDefault()
                  const direction = event.key === 'ArrowRight' ? 1 : -1
                  const nextIndex = (index + direction + platforms.length) % platforms.length
                  setActivePlatform(platforms[nextIndex].platform)
                  tabRefs.current[nextIndex]?.focus()
                }}
              >
                <PlatformMark platform={platform.platform} size="sm" />
              </button>
            ))}
          </div>
          {active ? <PlatformBreakdown platform={active} labelledBy={`breakdown-tab-${activeIndex}`} /> : null}
        </>
      ) : null}
    </main>
  )
}

export default Breakdown
