import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { apiGet, ApiError } from './api/client'
import type { MetaRestaurantResponse } from './api/types'
import { groupRestaurants } from './restaurantGroups'
import { useSelection } from './store/SelectionContext'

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

  const groups = groupRestaurants(rows)

  return (
    <main>
      <header>
        <p className="eyebrow">Cartly</p>
        <h1>Choose a restaurant</h1>
        <p>{country} / {city} / {location}</p>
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
        <p className="empty-state">No restaurants are available at this location.</p>
      ) : null}

      {!loading && !error ? (
        <section className="restaurant-list" aria-label="Restaurants">
          {groups.map((group) => {
            const selected = selection.restaurantId === group.restaurant_id
            return (
              <article className="restaurant-card" key={group.restaurant_id}>
                <h2>{group.restaurant}</h2>
                <p>Platforms: {group.platforms.join(', ')}</p>
                {group.platforms.length === 1 ? (
                  <p>Only on {group.platforms[0]}, comparison not possible</p>
                ) : null}
                <button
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
                </button>
              </article>
            )
          })}
        </section>
      ) : null}
    </main>
  )
}

export default Restaurants
