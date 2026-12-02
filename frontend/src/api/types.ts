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
  handoff_url: string | null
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

export interface MenuParityAnalyticsResponse {
  restaurant: string
  country: string
  city: string
  location: string
  matched_count: number
  union_count: number
  parity_rate: number
  talabat_only_count: number
  noon_only_count: number
}

export type BasketPlatformStatus = 'unavailable' | 'complete' | 'partial'
export type BasketCompletenessStatus = 'complete' | 'partial' | 'unknown' | null
export type BasketItemReason = 'rejected_price' | 'not_found_in_incomplete_capture'
export type BasketCurrentAvailability =
  | 'available'
  | 'collection_failed'
  | 'collection_partial'
  | 'no_data'
  | 'closed'
  | 'empty'
  | 'no_usable_items'
export type BasketFreshnessStatus = 'fresh' | 'recent' | 'aging' | 'stale' | null
export type BasketTotalStatus = 'complete' | 'partial' | 'items_only' | null
export type BasketConfidence = 'low' | 'medium' | 'high'
export type BasketTrustLevel = 'LOW' | 'MEDIUM' | 'HIGH'
export type BasketComparisonBasis = 'known_total' | 'item_subtotal' | null
export type BasketDeliveryFeeStatus = 'address_dependent'
export type BasketWinnerReason =
  | 'Equal basket cost'
  | 'Lower item subtotal'
  | 'Lower cost after delivery fee'
  | 'Lower cost after discount'
  | 'Lower known basket cost'
  | 'Only complete basket available'
  | null
export type UnknownCostComponent = 'delivery_fee' | 'service_fee' | 'discount' | 'tax'
export type BasketScoreBand = 'excellent' | 'good' | 'fair' | 'low' | 'ineligible' | 'unavailable'

export interface BasketServiceFeeBasis {
  rule: string
  rate: number
  minimum: number
  maximum: number
  source: string
  observed_on: string
  verified: boolean
  verification_status: 'unverified' | 'verified'
  assumes_prepaid: boolean
}

export interface BasketItemRequest {
  name: string
  quantity: number
}

export interface BasketItemResult {
  requested_name: string
  matched_name: string | null
  quantity: number
  unit_price: number | null
  line_total: number | null
  available: boolean
  reason: BasketItemReason | null
  availability_note: string | null
}

export interface BasketComparisonSummary {
  cheapest_platform: string | null
  best_overall_platform: string | null
  best_deal_platform: string | null
  savings: number | null
  savings_percentage: number | null
  comparison_basis: BasketComparisonBasis
  winner_reason: BasketWinnerReason
  winner_confidence: BasketConfidence
}

export interface BasketComponentScores {
  price: number | null
  completeness: number | null
  freshness: number | null
  rating: number | null
  eta: number | null
  fee_transparency: number | null
}

export interface BasketPlatformResult {
  platform: string
  available: boolean
  status: BasketPlatformStatus
  completeness_status: BasketCompletenessStatus
  current_availability: BasketCurrentAvailability
  latest_collection_status: string | null
  snapshot_id: number | null
  snapshot_location: string | null
  collected_at: string | null
  age_minutes: number | null
  freshness_status: BasketFreshnessStatus
  freshness_label: string | null
  should_refresh: boolean
  items: BasketItemResult[]
  matched_items: BasketItemResult[]
  missing_items: BasketItemResult[]
  item_subtotal: number | null
  delivery_fee: number | null
  delivery_fee_status: BasketDeliveryFeeStatus
  service_fee: number | null
  service_fee_estimate: number | null
  service_fee_basis: BasketServiceFeeBasis
  items_plus_service_fee_estimate: number | null
  items_plus_service_fee_estimate_basis: string
  cash_handling_fee: number | null
  cash_handling_fee_note: string
  discount: number | null
  tax: number | null
  known_total: number | null
  estimated_total: number | null
  total_status: BasketTotalStatus
  complete: boolean
  confidence: BasketConfidence
  cartly_score: number | null
  score_band: BasketScoreBand
  component_scores: BasketComponentScores
  score_reasons: string[]
  score_confidence: BasketConfidence
  trust_confidence_level: BasketTrustLevel
  confidence_reasons: string[]
  unknown_cost_components: UnknownCostComponent[]
  checkout_validation_evidence_exists: boolean
  checkout_validation_sample_count: number
}

export interface BasketTrustSummary {
  confidence_level: BasketTrustLevel
  confidence_reasons: string[]
  freshness_by_platform: Record<string, BasketFreshnessStatus>
  unknown_cost_components_by_platform: Record<string, UnknownCostComponent[]>
  checkout_validation_evidence_exists: boolean
  checkout_validation_samples_by_platform: Record<string, number>
  high_confidence_validation_minimum: number
}

export interface BasketComparisonResponse {
  restaurant: string
  country: string
  city: string
  location: string
  items: BasketItemRequest[]
  requested_items: BasketItemRequest[]
  platforms: BasketPlatformResult[]
  cheapest_platform: string | null
  best_overall_platform: string | null
  best_deal_platform: string | null
  savings: number | null
  comparison: BasketComparisonSummary
  trust: BasketTrustSummary | null
}
