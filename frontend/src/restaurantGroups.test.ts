import { describe, expect, it } from 'vitest'
import { groupRestaurants } from './restaurantGroups'

describe('groupRestaurants', () => {
  it('groups multiple platforms and sorts names/platforms', () => {
    const result = groupRestaurants([
      { restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Talabat', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: null },
      { restaurant: 'Jazeel', restaurant_id: 'Jazeel', platform: 'Talabat', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: null },
      { restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Noon Food', location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: null },
    ])
    expect(result).toEqual([
      {
        restaurant: 'Jazeel',
        restaurant_id: 'Jazeel',
        platforms: ['Talabat'],
        rows: [{
          restaurant: 'Jazeel', restaurant_id: 'Jazeel', platform: 'Talabat',
          location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: null,
        }],
      },
      {
        restaurant: 'McDonald\'s',
        restaurant_id: 'McDonald\'s',
        platforms: ['Noon Food', 'Talabat'],
        rows: [
          {
            restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Talabat',
            location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: null,
          },
          {
            restaurant: 'McDonald\'s', restaurant_id: 'McDonald\'s', platform: 'Noon Food',
            location: 'Dubai Silicon Oasis', country: 'UAE', city: 'Dubai', handoff_url: null,
          },
        ],
      },
    ])
  })

  it('de-duplicates repeated platform rows', () => {
    const row = { restaurant: 'KFC', restaurant_id: 'KFC', platform: 'Talabat', location: 'Deira', country: 'UAE', city: 'Dubai', handoff_url: null }
    expect(groupRestaurants([row, row])[0].platforms).toEqual(['Talabat'])
    expect(groupRestaurants([row, row])[0].rows).toHaveLength(2)
  })

  it('handles a single platform and empty input', () => {
    expect(groupRestaurants([{ restaurant: 'KFC', restaurant_id: 'KFC', platform: 'Talabat', location: 'Deira', country: 'UAE', city: 'Dubai', handoff_url: null }])[0].platforms).toEqual(['Talabat'])
    expect(groupRestaurants([])).toEqual([])
  })
})
