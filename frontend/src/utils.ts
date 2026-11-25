import type { MetaLocationResponse } from './api/types'

export type LocationGroups = Record<string, Record<string, string[]>>

export function groupLocations(locations: MetaLocationResponse[]): LocationGroups {
  const groups: LocationGroups = {}
  for (const row of locations) {
    groups[row.country] ??= {}
    groups[row.country][row.city] ??= []
    if (!groups[row.country][row.city].includes(row.location)) {
      groups[row.country][row.city].push(row.location)
    }
  }
  return groups
}

export function relativeTime(value: string | null, now: Date = new Date()): string {
  if (!value) return 'no data yet'
  const collected = new Date(value)
  if (Number.isNaN(collected.getTime())) return 'no data yet'

  const minutes = Math.max(0, Math.floor((now.getTime() - collected.getTime()) / 60000))
  if (minutes < 1) return 'less than a minute ago'
  if (minutes < 60) return `${minutes} minute${minutes === 1 ? '' : 's'} ago`

  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} hour${hours === 1 ? '' : 's'} ago`

  const days = Math.floor(hours / 24)
  return `${days} day${days === 1 ? '' : 's'} ago`
}
