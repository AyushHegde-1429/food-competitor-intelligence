import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { apiGet, ApiError } from './api/client'
import type { MenuPlatformStatus, MenuResponse } from './api/types'
import { useSelection } from './store/SelectionContext'
import { normalizeBasketName, useBasket } from './store/BasketContext'
import { Button } from './components/Button'
import { FreshnessChip } from './components/FreshnessChip'
import { PlatformMark } from './components/PlatformMark'
import { Stepper } from './components/Stepper'

export function addDisabledReason(item: MenuResponse['platforms'][number]['items'][number]): string | null {
  const reasons: string[] = []
  if (item.price === null || item.price_status === 'unknown') reasons.push('Price unavailable')
  if (item.available === false) reasons.push('Unavailable')
  return reasons.length > 0 ? reasons.join('. ') : null
}

export interface CombinedMenuItem {
  key: string
  name: string
  category: string | null
  byPlatform: Record<string, MenuResponse['platforms'][number]['items'][number] | undefined>
}

export function combineMenuItems(menu: MenuResponse): CombinedMenuItem[] {
  const combined = new Map<string, CombinedMenuItem>()
  for (const platform of menu.platforms) {
    for (const item of platform.items) {
      const key = normalizeBasketName(item.name)
      const existing = combined.get(key)
      if (existing) {
        existing.byPlatform[platform.platform] = item
      } else {
        combined.set(key, {
          key,
          name: item.name.trim().replace(/\s+/g, ' '),
          category: item.category,
          byPlatform: { [platform.platform]: item },
        })
      }
    }
  }
  return [...combined.values()]
}

function itemAddDisabledReason(item: CombinedMenuItem): string | null {
  const rows = Object.values(item.byPlatform).filter((row) => row !== undefined)
  if (rows.some((row) => addDisabledReason(row) === null)) return null
  const reasons = [...new Set(rows.flatMap((row) => addDisabledReason(row)?.split('. ') ?? []))]
  return reasons.join('. ') || 'Price unavailable'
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
  const { addItem, setQuantity, items: basketItems } = useBasket()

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
    <main className="menu-page">
      <header className="menu-hero">
        <h1>{menu?.restaurant || restaurantId || 'Menu'}</h1>
        <p className="muted">{country} · {city} · {location}</p>
        <nav className="page-links">
          <Link to={restaurantParams}>Change restaurant</Link>
          <Link to={locationParams}>Change location</Link>
        </nav>
      </header>

      <div className="menu-controls">
        <label>
          <span className="sr-only">Search this menu</span>
          <input value={q} onChange={(event) => setQ(event.target.value)} placeholder="Search this menu" />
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
        <>
          <section className="menu-platform-statuses" aria-label="Platform menu status">
            {menu.platforms.map((platform) => (
              <article className="menu-platform-status" key={platform.platform}>
                <PlatformMark platform={platform.platform} size="sm" />
                <p className="platform-status">{menuStatusMessage(platform.status)}</p>
                <FreshnessChip
                  status={platform.freshness_status}
                  checkedAt={platform.checked_at}
                  shouldRefresh={platform.should_refresh}
                />
                {platform.invalid_item_count > 0 ? (
                  <p>{platform.invalid_item_count} {platform.invalid_item_count === 1 ? 'item hidden' : 'items hidden'} because of invalid data</p>
                ) : null}
                {platform.items_truncated ? (
                  <p>Showing first {limit} items. Search to narrow the list.</p>
                ) : null}
              </article>
            ))}
          </section>
          <h2 className="menu-section-title">Build it once. Compare both.</h2>
          <p className="menu-section-subtitle">Item prices in AED · Fees, shown separately</p>
          <section className="menu-item-list" aria-label="Menu items">
            {combineMenuItems(menu).map((item) => {
              const basketItem = basketItems.find((entry) => normalizeBasketName(entry.name) === item.key)
              const disabledReason = itemAddDisabledReason(item)
              const onlyPlatform = menu.platforms.length === 2
                && menu.platforms.every((platform) => platform.available)
                ? menu.platforms.find((platform) => !item.byPlatform[platform.platform])?.platform
                : undefined
              return (
                <article className="menu-item-card" key={item.key}>
                  <header className="menu-item-card__heading">
                    <span className="menu-item-initial" aria-hidden="true">
                      {item.name.split(/\s+/).slice(0, 2).map((word) => word[0]).join('').toLocaleUpperCase()}
                    </span>
                    <div className="menu-item-name">
                      <h3>{item.name}</h3>
                      {item.category ? <span className="category">{item.category}</span> : null}
                      {onlyPlatform ? <span className="only-on">Only on {menu.platforms.find((platform) => item.byPlatform[platform.platform])?.platform}</span> : null}
                    </div>
                    {basketItem ? (
                      <Stepper
                        value={basketItem.quantity}
                        onChange={(quantity) => setQuantity(item.name, quantity)}
                        label={`${item.name} quantity`}
                      />
                    ) : (
                      <Button
                        className="menu-add-button"
                        aria-label={`Add ${item.name} to basket`}
                        disabled={disabledReason !== null}
                        onClick={() => addItem(item.name)}
                      >
                        Add
                      </Button>
                    )}
                  </header>
                  <div className="menu-platform-prices">
                    {menu.platforms.map((platform) => {
                      const platformItem = item.byPlatform[platform.platform]
                      const priceText = !platformItem
                        || platformItem.price === null
                        || platformItem.price_status === 'unknown'
                        ? 'Price unavailable'
                        : `AED ${platformItem.price.toFixed(2)}`
                      return (
                        <div className="menu-platform-price" key={platform.platform}>
                          <span>{platform.platform}</span>
                          <strong className={!platformItem ? 'muted' : ''}>{priceText}</strong>
                          {platformItem?.available === false ? <span className="unavailable">Unavailable</span> : null}
                        </div>
                      )
                    })}
                  </div>
                  {!basketItem && disabledReason ? (
                    <span className="add-disabled-reason">Cannot add: {disabledReason}</span>
                  ) : null}
                </article>
              )
            })}
          </section>
        </>
      ) : null}
    </main>
  )
}

export default Menu
