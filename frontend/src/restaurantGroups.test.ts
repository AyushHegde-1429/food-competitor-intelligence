import { describe, expect, it } from 'vitest'
import { groupRestaurants } from './restaurantGroups'

describe('groupRestaurants', () => {
  it('groups multiple platforms and sorts names/platforms', () => {
    const result = groupRestaurants([
      { restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Talabat', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai' },
      { restaurant: 'Jazeel', restaurant_id: 'Jazeel', platform: 'Talabat', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai' },
      { restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Noon Food', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai' },
    ])
    expect(result).toEqual([
      { restaurant: 'Jazeel', restaurant_id: 'Jazeel', platforms: ['Talabat'] },
      { restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platforms: ['Noon Food', 'Talabat'] },
    ])
  })

  it('de-duplicates repeated platform rows', () => {
    const row = { restaurant: 'KFC', restaurant_id: 'KFC', platform: 'Talabat', location: 'Deira', country: 'UAE', city: 'Dubai' }
    expect(groupRestaurants([row, row])[0].platforms).toEqual(['Talabat'])
  })

  it('handles a single platform and empty input', () => {
    expect(groupRestaurants([{ restaurant: 'KFC', restaurant_id: 'KFC', platform: 'Talabat', location: 'Deira', country: 'UAE', city: 'Dubai' }])[0].platforms).toEqual(['Talabat'])
    expect(groupRestaurants([])).toEqual([])
  })
})
