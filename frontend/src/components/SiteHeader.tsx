import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Wordmark } from './Wordmark'
import { useSelection } from '../store/SelectionContext'

export function SiteHeader() {
  const { selection } = useSelection()
  const current = useLocation()
  const navigate = useNavigate()
  const locationLabel = selection.city && selection.location
    ? `${selection.country} · ${selection.city} · ${selection.location}`
    : 'Choose area'

  return (
    <div className="site-header">
      <Link to="/" className="site-brand" aria-label="Cartly Explore">
        <Wordmark />
      </Link>
      <nav aria-label="Main navigation">
        <Link to="/" aria-current={current.pathname === '/' || current.pathname === '/restaurants' ? 'page' : undefined}>
          Explore
        </Link>
      </nav>
      <button
        type="button"
        className="location-trigger"
        aria-label={`Change location, current location ${locationLabel}`}
        onClick={() => navigate('/')}
      >
        <span aria-hidden="true">⌖</span>
        <span>{locationLabel}</span>
        <span aria-hidden="true">⌄</span>
      </button>
    </div>
  )
}
