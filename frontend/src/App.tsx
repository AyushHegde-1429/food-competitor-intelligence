import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { apiGet, ApiError } from './api/client'
import type { MetaLocationResponse, MetaSummaryResponse } from './api/types'
import { useSelection } from './store/SelectionContext'
import { groupLocations, relativeTime } from './utils'

function App() {
  const [locations, setLocations] = useState<MetaLocationResponse[]>([])
  const [summary, setSummary] = useState<MetaSummaryResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [retryCount, setRetryCount] = useState(0)
  const { selection, selectLocation, resetSelection } = useSelection()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()

  useEffect(() => {
    const country = searchParams.get('country') ?? ''
    const city = searchParams.get('city') ?? ''
    const location = searchParams.get('location') ?? ''
    if (country || city || location) {
      selectLocation({ country, city, location })
    }
  }, [searchParams, selectLocation])

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [locationRows, summaryRow] = await Promise.all([
        apiGet<MetaLocationResponse[]>('/meta/locations'),
        apiGet<MetaSummaryResponse>('/meta/summary'),
      ])
      setLocations(locationRows)
      setSummary(summaryRow)
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : caught instanceof Error ? caught.message : 'Unable to load data')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load, retryCount])

  const groups = groupLocations(locations)
  const countries = Object.keys(groups).sort((a, b) => a.localeCompare(b))
  const cities = selection.country ? Object.keys(groups[selection.country] ?? {}).sort((a, b) => a.localeCompare(b)) : []
  const locationNames = selection.country && selection.city
    ? [...(groups[selection.country]?.[selection.city] ?? [])].sort((a, b) => a.localeCompare(b))
    : []

  const chooseCountry = (country: string) => {
    resetSelection()
    if (country) {
      selectLocation({ country, city: '', location: '' })
      navigate(`/?country=${encodeURIComponent(country)}`, { replace: true })
    } else {
      navigate('/', { replace: true })
    }
  }

  const chooseCity = (city: string) => {
    selectLocation({ country: selection.country, city, location: '' })
    const params = new URLSearchParams({ country: selection.country, city })
    navigate(`/?${params}`, { replace: true })
  }

  const chooseLocation = (location: string) => {
    selectLocation({ country: selection.country, city: selection.city, location })
    const params = new URLSearchParams({
      country: selection.country,
      city: selection.city,
      location,
    })
    navigate(`/?${params}`, { replace: true })
  }

  return (
    <main className="discover-home">
      <header className="discover-hero">
        <h1>Same meal.<br />Smarter total.</h1>
        <p className="discover-subtitle">Same basket. Both platforms. Fees shown where known.</p>
        {summary ? (
          <p className="summary-line">
            {summary.latest_successful_collection_at
              ? `Data last collected ${relativeTime(summary.latest_successful_collection_at)}`
              : 'no data yet'}
          </p>
        ) : null}
      </header>

      {loading ? <p role="status">Loading locations…</p> : null}

      {error ? (
        <div className="error-panel" role="alert">
          <p>{error}</p>
          <button type="button" onClick={() => setRetryCount((count) => count + 1)}>Retry</button>
        </div>
      ) : null}

      {!loading && !error && locations.length === 0 ? (
        <p className="empty-state">No locations are available yet.</p>
      ) : null}

      {!loading && !error && locations.length > 0 ? (
        <section className="location-form" aria-label="Location selection">
          <h2>Choose your area</h2>
          <label>
            Country
            <select value={selection.country} onChange={(event) => chooseCountry(event.target.value)}>
              <option value="">Select country</option>
              {countries.map((country) => <option key={country} value={country}>{country}</option>)}
            </select>
          </label>

          <label>
            City
            <select value={selection.city} disabled={!selection.country} onChange={(event) => chooseCity(event.target.value)}>
              <option value="">Select city</option>
              {cities.map((city) => <option key={city} value={city}>{city}</option>)}
            </select>
          </label>

          <label>
            Location
            <select value={selection.location} disabled={!selection.city} onChange={(event) => chooseLocation(event.target.value)}>
              <option value="">Select location</option>
              {locationNames.map((location) => <option key={location} value={location}>{location}</option>)}
            </select>
          </label>
        </section>
      ) : null}

      {selection.location ? (
        <>
          <p className="selected-location">{selection.city} · {selection.location}</p>
          <button
            type="button"
            onClick={() => {
              const params = new URLSearchParams({
                country: selection.country,
                city: selection.city,
                location: selection.location,
              })
              navigate(`/restaurants?${params}`)
            }}
          >
            View restaurants
          </button>
        </>
      ) : null}
    </main>
  )
}

export default App
