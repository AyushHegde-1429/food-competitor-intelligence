import { describe, expect, it } from 'vitest'
import { groupLocations, relativeTime } from './utils'

describe('groupLocations', () => {
  it('groups country, city, and distinct locations', () => {
    expect(groupLocations([
      { country: 'UAE', city: 'Dubai', location: 'Dubai Silicon Oasis' },
      { country: 'UAE', city: 'Dubai', location: 'Dubai Silicon Oasis' },
      { country: 'UAE', city: 'Dubai', location: 'Deira' },
      { country: 'UAE', city: 'Abu Dhabi', location: 'Central' },
    ])).toEqual({
      UAE: {
        Dubai: ['Dubai Silicon Oasis', 'Deira'],
        'Abu Dhabi': ['Central'],
      },
    })
  })
})

describe('relativeTime', () => {
  it('returns no-data fallback for null', () => {
    expect(relativeTime(null)).toBe('no data yet')
  })

  it('returns a relative timestamp', () => {
    const now = new Date('2026-11-25T20:00:00Z')
    expect(relativeTime('2026-11-25T19:30:00Z', now)).toBe('30 minutes ago')
  })
})
