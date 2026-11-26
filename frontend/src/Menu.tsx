import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { apiGet, ApiError } from './api/client'
import type { MenuPlatformStatus, MenuResponse } from './api/types'
import { useSelection } from './store/SelectionContext'
import { normalizeBasketName, useBasket } from './store/BasketContext'
import { relativeTime } from './utils'

export function addDisabledReason(item: MenuResponse['platforms'][number]['items'][number]): string | null {
  const reasons: string[] = []
  if (item.price === null || item.price_status === 'unknown') reasons.push('Price unavailable')
  if (item.available === false) reasons.push('Unavailable')
  return reasons.length > 0 ? reasons.join('. ') : null
}

export function menuStatusMessage(status: MenuPlatformStatus): string {
  switch (status) {
    case 'available': return 'Menu available'
    case 'closed': return 'Restaurant is closed or unavailable'
    case 'empty': return 'The latest collection returned an empty menu'
    case 'collection_failed': return 'The latest collection failed'
    case 'collection_partial': return 'The latest collection was partial'
    case 'no_data': return 'No menu data is available yet'
    case 'no_usable_items': return 'No usable menu items are available'
    case 'invalid': return 'The newest menu contains invalid item data'
  }
}

export function menuPageStatusMessage(status: number, detail?: string): string {
  if (status === 422) return 'Missing or invalid menu parameters.'
  if (status === 404) return 'The location, restaurant, or platform was not found.'
  if (status === 400) return 'The location is ambiguous. Go back and choose a country and city.'
  return detail ? `Unable to load menu: ${detail}` : 'Unable to load menu.'
}

function Menu() {
  const [searchParams, setSearchParams] = useSearchParams()
  const country = searchParams.get('country') ?? ''
  const city = searchParams.get('city') ?? ''
  const location = searchParams.get('location') ?? ''
  const restaurantId = searchParams.get('restaurant_id') ?? ''
  const qParam = searchParams.get('q') ?? ''
  const [q, setQ] = useState(qParam)
  const [debouncedQ, setDebouncedQ] = useState(qParam)
  const [limit, setLimit] = useState(50)
  const [menu, setMenu] = useState<MenuResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [retryCount, setRetryCount] = useState(0)
  const { selectLocation, selectRestaurant } = useSelection()
  const { addItem, items: basketItems } = useBasket()

  useEffect(() => {
    selectLocation({ country, city, location })
    if (restaurantId) selectRestaurant(restaurantId)
  }, [country, city, location, restaurantId, selectLocation, selectRestaurant])

  useEffect(() => {
    const timeout = window.setTimeout(() => setDebouncedQ(q), 300)
    return () => window.clearTimeout(timeout)
  }, [q])

  useEffect(() => {
    const next = new URLSearchParams(searchParams)
    if (q) next.set('q', q)
    else next.delete('q')
    setSearchParams(next, { replace: true })
  }, [q, setSearchParams])

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    if (!country || !city || !location || !restaurantId) {
      setMenu(null)
      setError(menuPageStatusMessage(422))
      setLoading(false)
      return
    }
    try {
      const params = new URLSearchParams({
        restaurant: restaurantId,
        country,
        city,
        location,
        limit: String(limit),
      })
      if (debouncedQ) params.set('q', debouncedQ)
      const response = await apiGet<MenuResponse>(`/menu?${params}`)
      setMenu(response)
    } catch (caught) {
      if (caught instanceof ApiError) setError(menuPageStatusMessage(caught.status, caught.detail))
      else setError('Network failure. Check that the Cartly backend is running and try again.')
    } finally {
      setLoading(false)
    }
  }, [country, city, location, restaurantId, debouncedQ, limit])

  useEffect(() => {
    void load()
  }, [load, retryCount])

  const restaurantParams = useMemo(() => {
    const params = new URLSearchParams({ country, city, location })
    return `/restaurants?${params}`
  }, [country, city, location])

  const locationParams = useMemo(() => {
    const params = new URLSearchParams({ country, city, location })
    return `/?${params}`
  }, [country, city, location])

  const noMatchingItems = !loading && !error && menu
    ? menu.platforms.every((platform) => platform.items.length === 0)
    : false

  return (
    <main>
      <header>
        <p className="eyebrow">Cartly</p>
        <h1>Menu</h1>
        <p>{country} / {city} / {location} / {restaurantId}</p>
        <nav className="page-links">
          <Link to={restaurantParams}>Change restaurant</Link>
          <Link to={locationParams}>Change location</Link>
        </nav>
      </header>

      <div className="menu-controls">
        <label>
          Search items
          <input value={q} onChange={(event) => setQ(event.target.value)} placeholder="Search by item name" />
        </label>
        <label>
          <input
            type="checkbox"
            checked={limit === 100}
            onChange={(event) => setLimit(event.target.checked ? 100 : 50)}
          />
          Show up to 100
        </label>
      </div>

      {loading ? <p role="status">Loading menu…</p> : null}

      {error ? (
        <div className="error-panel" role="alert">
          <p>{error}</p>
          <button type="button" onClick={() => setRetryCount((count) => count + 1)}>Retry</button>
        </div>
      ) : null}

      {!loading && !error && noMatchingItems ? (
        <p className="empty-state">
          {debouncedQ ? 'No items match your search.' : 'No menu items are available.'}
        </p>
      ) : null}

      {!loading && !error && menu ? (
        <section className="platform-grid" aria-label="Platform menus">
          {menu.platforms.map((platform) => (
            <article className="platform-card" key={platform.platform}>
              <h2>{platform.platform}</h2>
              <p className="platform-status">{menuStatusMessage(platform.status)}</p>
              {platform.freshness_label ? <span className="freshness-badge">{platform.freshness_label}</span> : null}
              {platform.checked_at ? <p>Checked {relativeTime(platform.checked_at)}</p> : <p>Never checked</p>}
              {(platform.freshness_status === 'stale' || platform.freshness_status === 'aging' || platform.should_refresh) ? (
                <p className="warning">Prices may be outdated or need refreshing.</p>
              ) : null}
              {platform.invalid_item_count > 0 ? (
                <p>{platform.invalid_item_count} {platform.invalid_item_count === 1 ? 'item hidden' : 'items hidden'} because of invalid data</p>
              ) : null}
              {platform.items_truncated ? (
                <p>Showing first {limit} items. Search to narrow the list.</p>
              ) : null}

              <ul className="menu-items">
                {platform.items.map((item, index) => {
                  const disabledReason = addDisabledReason(item)
                  const basketItem = basketItems.find((entry) => normalizeBasketName(entry.name) === normalizeBasketName(item.name))
                  return (
                    <li key={`${item.name}-${item.platform_item_id ?? index}`}>
                      <strong>{item.name}</strong>
                      {item.category ? <span className="category">{item.category}</span> : null}
                      <span>
                        {item.price === null || item.price_status === 'unknown'
                          ? 'Price unavailable'
                          : `AED ${item.price.toFixed(2)}`}
                      </span>
                      {item.available === false ? <span className="unavailable">Unavailable</span> : null}
                      <button
                        type="button"
                        aria-label={`Add ${item.name} to basket`}
                        disabled={disabledReason !== null}
                        onClick={() => addItem(item.name)}
                      >
                        Add
                      </button>
                      {disabledReason ? (
                        <span className="add-disabled-reason">Cannot add: {disabledReason}</span>
                      ) : null}
                      {basketItem ? <span>In basket: {basketItem.quantity}</span> : null}
                    </li>
                  )
                })}
              </ul>
            </article>
          ))}
        </section>
      ) : null}
    </main>
  )
}

export default Menu
