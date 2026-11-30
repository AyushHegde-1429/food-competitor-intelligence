import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { apiGet, ApiError } from './api/client'
import type { MenuParityAnalyticsResponse, MetaRestaurantResponse } from './api/types'
import { groupRestaurants } from './restaurantGroups'
import { useSelection } from './store/SelectionContext'
import { Button } from './components/Button'
import { Chip } from './components/Chip'
import { PlatformMark } from './components/PlatformMark'
import { Wordmark } from './components/Wordmark'

export function statusMessage(status: number, detail?: string): string {
  if (status === 422) return 'Missing location. Choose a country, city, and location first.'
  if (status === 404) return 'Unknown location. Choose a location from the available locations.'
  if (status === 400) return 'This location is ambiguous. Tell us the country and city by choosing both again.'
  return detail ? `Unable to load restaurants: ${detail}` : 'Unable to load restaurants.'
}

function Restaurants() {
  const [searchParams] = useSearchParams()
  const country = searchParams.get('country') ?? ''
  const city = searchParams.get('city') ?? ''
  const location = searchParams.get('location') ?? ''
  const { selection, selectLocation, selectRestaurant } = useSelection()
  const [rows, setRows] = useState<MetaRestaurantResponse[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [retryCount, setRetryCount] = useState(0)
  const [query, setQuery] = useState('')
  const [platformFilter, setPlatformFilter] = useState<string | null>(null)
  const [parityByRestaurant, setParityByRestaurant] = useState<Record<string, number>>({})
  const navigate = useNavigate()

  useEffect(() => {
    selectLocation({ country, city, location })
  }, [country, city, location, selectLocation])

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)

    if (!country || !city || !location) {
      setRows([])
      setError(statusMessage(422))
      setLoading(false)
      return
    }

    try {
      const params = new URLSearchParams({ location, country, city })
      const result = await apiGet<MetaRestaurantResponse[]>(`/meta/restaurants?${params}`)
      setRows(result)
      const candidates = groupRestaurants(result).filter((group) => (
        group.platforms.includes('Talabat') && group.platforms.includes('Noon Food')
      ))
      const parityEntries = await Promise.all(candidates.map(async (group) => {
        const parityParams = new URLSearchParams({
          restaurant: group.restaurant_id,
          country,
          city,
          location,
        })
        try {
          const parity = await apiGet<MenuParityAnalyticsResponse>(`/analytics/parity?${parityParams}`)
          const hasItemsFromBothPlatforms = parity.matched_count > 0
            || (parity.talabat_only_count > 0 && parity.noon_only_count > 0)
          if (!Number.isFinite(parity.parity_rate) || parity.union_count <= 0 || !hasItemsFromBothPlatforms) {
            return null
          }
          return [group.restaurant_id, parity.parity_rate] as const
        } catch {
          return null
        }
      }))
      setParityByRestaurant(Object.fromEntries(
        parityEntries.filter((entry): entry is readonly [string, number] => entry !== null),
      ))
    } catch (caught) {
      if (caught instanceof ApiError) {
        setError(statusMessage(caught.status, caught.detail))
      } else {
        setError('Network failure. Check that the Cartly backend is running and try again.')
      }
    } finally {
      setLoading(false)
    }
  }, [country, city, location])

  useEffect(() => {
    void load()
  }, [load, retryCount])

  const locationParams = new URLSearchParams()
  if (country) locationParams.set('country', country)
  if (city) locationParams.set('city', city)
  if (location) locationParams.set('location', location)
  const changeLocationHref = locationParams.size
    ? `/?${locationParams}`
    : '/'

  const allGroups = groupRestaurants(rows)
  const groups = allGroups.filter((group) => (
    (!platformFilter || group.platforms.includes(platformFilter))
    && group.restaurant.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase())
  ))
  const availablePlatforms = [...new Set(allGroups.flatMap((group) => group.platforms))]
    .sort((a, b) => a.localeCompare(b))

  return (
    <main>
      <header className="discover-hero">
        <Wordmark />
        <h1>Choose a restaurant</h1>
        <p>{country} · {city} · {location}</p>
        <Link to={changeLocationHref}>Change location</Link>
      </header>

      {loading ? <p role="status">Loading restaurants…</p> : null}

      {error ? (
        <div className="error-panel" role="alert">
          <p>{error}</p>
          <button type="button" onClick={() => setRetryCount((count) => count + 1)}>Retry</button>
        </div>
      ) : null}

      {!loading && !error && groups.length === 0 ? (
        <p className="empty-state">{allGroups.length === 0 ? 'No restaurants are available at this location.' : 'No restaurants match this search.'}</p>
      ) : null}

      {!loading && !error ? (
        <>
          <label className="search-field">
            <span className="sr-only">Search restaurants</span>
            <span aria-hidden="true">⌕</span>
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search restaurants"
            />
          </label>
          <div className="discover-filters" aria-label="Filter restaurants by platform">
            <Chip aria-pressed={platformFilter === null} onClick={() => setPlatformFilter(null)}>All food</Chip>
            {availablePlatforms.map((platform) => (
              <Chip
                key={platform}
                aria-pressed={platformFilter === platform}
                onClick={() => setPlatformFilter((current) => current === platform ? null : platform)}
              >
                {platform}
              </Chip>
            ))}
          </div>
          <section className="restaurant-list" aria-label="Restaurants">
          {groups.map((group) => {
            const selected = selection.restaurantId === group.restaurant_id
            return (
              <article className="restaurant-card" key={group.restaurant_id}>
                <header className="restaurant-card__header">
                  <div>
                    <h2>{group.restaurant}</h2>
                    <p className="muted">Same restaurant · {group.platforms.length} {group.platforms.length === 1 ? 'platform' : 'platforms'}</p>
                  </div>
                  <span aria-hidden="true">›</span>
                </header>
                <div className="restaurant-platforms">
                  {group.platforms.map((platform) => <PlatformMark key={platform} platform={platform} size="sm" />)}
                  {parityByRestaurant[group.restaurant_id] !== undefined ? (
                    <span className="parity-chip">Menu match {Math.round(parityByRestaurant[group.restaurant_id] * 100)}%</span>
                  ) : null}
                </div>
                {group.platforms.length === 1 ? (
                  <p>Only on {group.platforms[0]}, comparison not possible</p>
                ) : null}
                <Button
                  variant="outline"
                  type="button"
                  aria-pressed={selected}
                  onClick={() => {
                    const handoffUrls = Object.fromEntries(
                      rows
                        .filter((row) => row.restaurant_id === group.restaurant_id)
                        .map((row) => [row.platform, row.handoff_url]),
                    )
                    selectRestaurant(group.restaurant_id, handoffUrls)
                    const params = new URLSearchParams({
                      country,
                      city,
                      location,
                      restaurant_id: group.restaurant_id,
                    })
                    navigate(`/menu?${params}`)
                  }}
                >
                  {selected ? 'Selected' : 'Select restaurant'}
                </Button>
              </article>
            )
          })}
          </section>
        </>
      ) : null}
    </main>
  )
}

export default Restaurants
