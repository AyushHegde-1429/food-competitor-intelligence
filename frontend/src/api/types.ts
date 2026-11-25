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
