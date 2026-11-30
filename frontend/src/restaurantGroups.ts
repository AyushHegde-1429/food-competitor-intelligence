import type { MetaRestaurantResponse } from './api/types'

export interface RestaurantGroup {
  restaurant: string
  restaurant_id: string
  platforms: string[]
  rows: MetaRestaurantResponse[]
}

export function groupRestaurants(rows: MetaRestaurantResponse[]): RestaurantGroup[] {
  const grouped = new Map<string, RestaurantGroup>()

  for (const row of rows) {
    const existing = grouped.get(row.restaurant_id)
    if (existing) {
      if (!existing.platforms.includes(row.platform)) existing.platforms.push(row.platform)
      existing.rows.push(row)
    } else {
      grouped.set(row.restaurant_id, {
        restaurant: row.restaurant,
        restaurant_id: row.restaurant_id,
        platforms: [row.platform],
        rows: [row],
      })
    }
  }

  return [...grouped.values()]
    .map((group) => ({
      ...group,
      rows: [...group.rows],
      platforms: [...group.platforms].sort((a, b) => a.localeCompare(b)),
    }))
    .sort((a, b) => a.restaurant.localeCompare(b.restaurant))
}
