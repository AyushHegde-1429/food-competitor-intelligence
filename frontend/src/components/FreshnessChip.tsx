import type { BasketFreshnessStatus } from '../api/types'
import { relativeTime } from '../utils'

export function FreshnessChip({
  status,
  checkedAt,
  shouldRefresh = false,
}: {
  status: BasketFreshnessStatus
  checkedAt: string | null
  shouldRefresh?: boolean
}) {
  const aging = status === 'aging' || status === 'stale' || shouldRefresh
  const checked = checkedAt ? `Checked ${relativeTime(checkedAt)}` : 'Never checked'
  return (
    <div className={`freshness-chip${aging ? ' freshness-chip--aging' : ''}`}>
      {aging ? <strong>Prices need a refresh</strong> : <strong>{status ?? 'Freshness unavailable'}</strong>}
      <span>{checked}</span>
    </div>
  )
}
