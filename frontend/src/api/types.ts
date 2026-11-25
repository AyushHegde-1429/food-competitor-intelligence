export interface MetaLocationResponse {
  country: string
  city: string
  location: string
}

export interface MetaRestaurantResponse {
  restaurant: string
  restaurant_id: string
  platform: string
  location: string
  country: string
  city: string
}

export type MenuPlatformStatus =
  | 'available'
  | 'closed'
  | 'empty'
  | 'collection_failed'
  | 'collection_partial'
  | 'no_data'
  | 'no_usable_items'
  | 'invalid'

export type MenuFreshnessStatus = 'fresh' | 'recent' | 'aging' | 'stale' | null
export type MenuPriceStatus = 'valid' | 'unknown'

export interface MenuItemResponse {
  name: string
  price: number | null
  price_status: MenuPriceStatus
  available: boolean | null
  category: string | null
  platform_item_id: string | null
  platform: string
  restaurant: string
  location: string
  checked_at: string | null
  status: MenuPlatformStatus
  freshness_status: MenuFreshnessStatus
  freshness_label: string | null
}

export interface MenuPlatformStateResponse {
  platform: string
  restaurant: string
  location: string
  status: MenuPlatformStatus
  available: boolean
  snapshot_id: number | null
  checked_at: string | null
  age_minutes: number | null
  freshness_status: MenuFreshnessStatus
  freshness_label: string | null
  should_refresh: boolean
  invalid_item_count: number
  items_truncated: boolean
  items: MenuItemResponse[]
}

export interface MenuResponse {
  restaurant: string
  restaurant_id: string
  location: string
  country: string
  city: string
  q: string | null
  limit: number
  limit_scope: 'per_platform'
  platforms: MenuPlatformStateResponse[]
}

export interface MetaSummaryResponse {
  locations: MetaLocationResponse[]
  location_count: number
  platforms: string[]
  platform_count: number
  restaurant_count: number
  latest_successful_collection_at: string | null
  freshness_distribution: {
    fresh: number
    recent: number
    aging: number
    stale: number
    unknown: number
  }
}
