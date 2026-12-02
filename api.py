import os
import secrets
import sqlite3
from datetime import datetime, timezone
from typing import Any, Literal

import database as database_module
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, StrictBool, field_validator
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from collectors import get_collector, list_platforms
from configurations import list_configurations
from database import (
    compare_latest,
    compare_basket,
    compare_menu_parity,
    get_competitive_price,
    get_collection_health_report,
    get_checkout_validation_summary,
    get_data_quality_report,
    get_deal_intelligence,
    get_market_analysis,
    get_overall_health_report,
    get_price_gap_analysis,
    record_checkout_validation,
    get_menu_intelligence,
    compare_menus,
    create_database,
    get_analytics,
    get_menu_price_history,
    get_price_history,
    get_snapshot,
    list_snapshots,
    save_data,
    get_collection_runs,
    ensure_canonical_item,
    record_item_mapping,
    match_item_names,
    evaluate_item_mapping_results,
    evaluate_labelled_item_pairs,
    generate_item_match_candidates,
    review_item_match_candidate,
    normalize_item_name,
    record_checkout_feedback,
    get_checkout_feedback_summary,
    save_basket,
    get_saved_basket,
    compare_saved_basket,
    list_saved_baskets,
    update_basket,
    record_collection_run,
    delete_basket,
    get_restaurant_parity,
    get_configured_locations,
    match_configured_locations,
    get_configured_restaurants,
    get_configured_restaurant_platforms,
    get_current_menu,
    get_meta_summary,
)


class CollectionRequest(BaseModel):
    platform: str
    country: str
    city: str
    restaurant: str
    location: str | None = None
    url: str
    items: list[str] = Field(default_factory=list)


class CollectionResponse(BaseModel):
    snapshot_id: int
    data: dict[str, Any]


class CollectionPlatformHealth(BaseModel):
    platform: str
    last_successful_snapshot_at: str | None
    age_seconds: float | None
    stale: bool


class CollectionSchedulerHealth(BaseModel):
    last_run_at: str | None
    targets_ok: int
    targets_failed: int
    blocked_hosts: list[str]
    interval_minutes: int
    platforms: list[CollectionPlatformHealth]


class MetaLocationResponse(BaseModel):
    country: str
    city: str
    location: str


class MetaRestaurantResponse(BaseModel):
    restaurant: str
    platform: str
    restaurant_id: str
    location: str
    country: str
    city: str
    handoff_url: str | None


class MetaSummaryResponse(BaseModel):
    locations: list[MetaLocationResponse]
    location_count: int
    platforms: list[str]
    platform_count: int
    restaurant_count: int
    latest_successful_collection_at: str | None
    freshness_distribution: dict[str, int]


class MenuItemResponse(BaseModel):
    name: str
    price: float | None
    price_status: str
    available: bool | None
    category: str | None
    platform_item_id: str | None
    platform: str
    restaurant: str
    location: str
    checked_at: str | None
    status: str
    freshness_status: str | None
    freshness_label: str | None


class MenuPlatformStateResponse(BaseModel):
    platform: str
    restaurant: str
    location: str
    status: str
    available: bool
    snapshot_id: int | None
    checked_at: str | None
    age_minutes: int | None
    freshness_status: str | None
    freshness_label: str | None
    should_refresh: bool
    invalid_item_count: int
    items_truncated: bool
    items: list[MenuItemResponse]


class MenuResponse(BaseModel):
    restaurant: str
    restaurant_id: str
    location: str
    country: str
    city: str
    q: str | None
    limit: int
    limit_scope: Literal["per_platform"]
    platforms: list[MenuPlatformStateResponse]


class ComparisonRow(BaseModel):
    platform: str
    price: float
    rating: float | None
    delivery_fee: float | None
    service_fee: float | None
    discount: float | None
    eta: str | None
    collected_at: str
    snapshot_id: int | None = None
    location: str | None = None
    age_minutes: int | None = None
    freshness_status: str | None = None
    freshness_label: str | None = None
    should_refresh: bool = True


class ComparisonResponse(BaseModel):
    results: list[ComparisonRow]
    cheapest_platform: str | None
    cheapest_price: float | None
    price_difference: float | None
    number_of_platforms_with_data: int
    status: str = "unknown"
    location: str | None = None
    platform_states: list[dict[str, Any]] = Field(default_factory=list)


class MenuPlatformSide(BaseModel):
    platform: str
    location: str | None
    snapshot_id: int | None
    collected_at: str | None
    item_count: int
    available: bool = False
    status: str = "unknown"
    age_minutes: int | None = None
    freshness_status: str | None = None
    freshness_label: str | None = None
    should_refresh: bool = True


class MenuComparisonItem(BaseModel):
    name: str
    prices: dict[str, float]
    cheapest_platform: str
    cheapest_price: float
    price_difference: float | None


class MenuComparisonResponse(BaseModel):
    restaurant: str
    country: str
    city: str
    location: str
    platforms: list[MenuPlatformSide]
    items: list[MenuComparisonItem]
    matched_item_count: int
    items_truncated: bool = False
    number_of_platforms_with_data: int


class BasketItemRequest(BaseModel):
    name: str = Field(min_length=1)
    quantity: int = Field(gt=0, strict=True)

    @field_validator("name")
    @classmethod
    def require_nonblank_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("Item name must not be blank")
        return name


class BasketComparisonRequest(BaseModel):
    restaurant: str = Field(min_length=1)
    country: str = Field(min_length=1)
    city: str = Field(min_length=1)
    location: str = Field(min_length=1)
    items: list[BasketItemRequest] = Field(min_length=1)

    @field_validator("restaurant", "country", "city", "location")
    @classmethod
    def require_nonblank_value(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Value must not be blank")
        return normalized


class BasketItemResult(BaseModel):
    requested_name: str
    matched_name: str | None
    quantity: int
    unit_price: float | None
    line_total: float | None
    available: bool
    reason: Literal["rejected_price", "not_found_in_incomplete_capture"] | None = None
    availability_note: str | None = None


class BasketComparisonSummary(BaseModel):
    cheapest_platform: str | None
    best_overall_platform: str | None
    best_deal_platform: str | None
    savings: float | None
    savings_percentage: float | None
    comparison_basis: str | None
    winner_reason: str | None
    winner_confidence: str


class BasketServiceFeeBasis(BaseModel):
    rule: str
    rate: float
    minimum: float
    maximum: float
    source: str
    observed_on: str
    verified: bool
    verification_status: Literal["unverified", "verified"]
    assumes_prepaid: bool


class BasketPlatformResult(BaseModel):
    platform: str
    available: bool
    status: str
    completeness_status: Literal["complete", "partial", "unknown"] | None = None
    current_availability: str = "unknown"
    latest_collection_status: str | None = None
    snapshot_id: int | None
    snapshot_location: str | None
    collected_at: str | None
    age_minutes: int | None
    freshness_status: str | None
    freshness_label: str | None
    should_refresh: bool
    items: list[BasketItemResult]
    matched_items: list[BasketItemResult]
    missing_items: list[BasketItemResult]
    item_subtotal: float | None
    delivery_fee: float | None
    delivery_fee_status: Literal["address_dependent"]
    service_fee: float | None
    service_fee_estimate: float | None
    service_fee_basis: BasketServiceFeeBasis
    items_plus_service_fee_estimate: float | None
    items_plus_service_fee_estimate_basis: str
    cash_handling_fee: float | None
    cash_handling_fee_note: str
    discount: float | None
    tax: float | None
    known_total: float | None
    estimated_total: float | None
    total_status: str | None
    complete: bool
    confidence: str
    cartly_score: float | None
    score_band: str
    component_scores: dict[str, float | None]
    score_reasons: list[str]
    score_confidence: str
    trust_confidence_level: str = "LOW"
    confidence_reasons: list[str] = Field(default_factory=list)
    unknown_cost_components: list[str] = Field(default_factory=list)
    checkout_validation_evidence_exists: bool = False
    checkout_validation_sample_count: int = 0


class BasketTrustSummary(BaseModel):
    confidence_level: str
    confidence_reasons: list[str]
    freshness_by_platform: dict[str, str | None]
    unknown_cost_components_by_platform: dict[str, list[str]]
    checkout_validation_evidence_exists: bool
    checkout_validation_samples_by_platform: dict[str, int]
    high_confidence_validation_minimum: int
    trust_confidence_level: str = "LOW"
    confidence_reasons: list[str] = Field(default_factory=list)
    unknown_cost_components: list[str] = Field(default_factory=list)
    checkout_validation_evidence_exists: bool = False
    checkout_validation_sample_count: int = 0


class BasketTrustSummary(BaseModel):
    confidence_level: str
    confidence_reasons: list[str]
    freshness_by_platform: dict[str, str | None]
    unknown_cost_components_by_platform: dict[str, list[str]]
    checkout_validation_evidence_exists: bool
    checkout_validation_samples_by_platform: dict[str, int]
    high_confidence_validation_minimum: int


class BasketComparisonResponse(BaseModel):
    restaurant: str
    country: str
    city: str
    location: str
    items: list[BasketItemRequest]
    requested_items: list[BasketItemRequest]
    platforms: list[BasketPlatformResult]
    cheapest_platform: str | None
    best_overall_platform: str | None
    best_deal_platform: str | None
    savings: float | None
    comparison: BasketComparisonSummary
    trust: BasketTrustSummary | None = None
    trust: BasketTrustSummary | None = None


class MenuParityPlatform(BaseModel):
    platform: str
    available: bool
    status: str = "unknown"
    age_minutes: int | None = None
    freshness_status: str | None = None
    freshness_label: str | None = None
    should_refresh: bool = True
    snapshot_id: int | None
    location: str | None
    collected_at: str | None
    total_items: int | None
    listed_items: int | None
    availability_rate: float | None


class MenuParityResponse(BaseModel):
    restaurant: str
    country: str
    city: str
    location: str
    status: str
    platform_a: str
    platform_b: str
    platforms: list[MenuParityPlatform]
    total_items_platform_a: int | None
    total_items_platform_b: int | None
    shared_items: int | None
    platform_a_only_count: int | None
    platform_b_only_count: int | None
    platform_a_only_items: list[str]
    platform_b_only_items: list[str]
    availability_rate_a: float | None
    availability_rate_b: float | None
    parity_score: float | None


class PriceHistoryObservation(BaseModel):
    snapshot_id: int
    collected_at: str
    price: float


class PriceHistoryResponse(BaseModel):
    item: str
    platform: str
    location: str
    days: int
    current_price: float | None
    current_availability: str = "unknown"
    current_freshness_status: str | None = None
    latest_historical_price: float
    average_price: float
    minimum_price: float
    maximum_price: float
    observation_count: int
    price_change: float
    price_change_percentage: float | None
    history: list[PriceHistoryObservation]


class DealIntelligenceResponse(BaseModel):
    restaurant: str
    item: str
    platform: str
    location: str
    days: int
    current_price: float | None
    historical_average: float | None
    historical_minimum: float | None
    historical_maximum: float | None
    observation_count: int
    difference_from_average: float | None
    difference_from_average_pct: float | None
    deal_status: str
    confidence: str
    freshness_status: str | None
    freshness_label: str | None = None
    current_availability: str = "unknown"


class CompetitivePlatformPrice(BaseModel):
    platform: str
    snapshot_id: int | None
    location: str | None
    collected_at: str | None
    age_minutes: int | None
    freshness_status: str | None
    freshness_label: str | None
    should_refresh: bool
    available: bool
    current_availability: str = "unknown"
    latest_collection_status: str | None = None
    item_name: str | None
    item_price: float | None
    difference_from_cheapest: float | None = None
    difference_from_cheapest_pct: float | None = None
    relative_price_position: str | None = None


class CompetitivePriceResponse(BaseModel):
    restaurant: str
    country: str
    city: str
    location: str
    item: str
    platforms: list[CompetitivePlatformPrice]
    comparable_platform_count: int
    cheapest_platform: str | None
    market_average_price: float | None
    price_difference: float | None
    price_difference_percentage: float | None
    comparison_basis: str | None
    confidence: str


class MenuIntelligenceResponse(BaseModel):
    restaurant: str
    country: str
    city: str
    location: str
    platforms: list[MenuParityPlatform]
    menu_parity: dict[str, Any]
    price_gaps: list[dict[str, Any]]
    platform_exclusive_items: list[dict[str, Any]]
    category_comparison: list[dict[str, Any]]
    opportunities: list[dict[str, Any]]
    confidence: str


class HistoryRow(BaseModel):
    platform: str
    item: str
    price: float
    collected_at: str


class AveragePrice(BaseModel):
    platform: str
    average_price: float
    observation_count: int


class CheapestItemPrice(BaseModel):
    item: str
    platform: str
    average_price: float
    observation_count: int


class PriceChange(BaseModel):
    platform: str
    item: str
    earliest_price: float
    latest_price: float
    price_change: float
    earliest_collected_at: str
    latest_collected_at: str


class AnalyticsResponse(BaseModel):
    total_snapshots: int
    total_platforms: int
    total_restaurants: int
    total_tracked_items: int
    number_of_price_observations: int
    average_item_price_by_platform: list[AveragePrice]
    cheapest_platform_by_item: list[CheapestItemPrice]
    price_changes: list[PriceChange]
    limit: int = 500
    truncated_sections: list[str] = Field(default_factory=list)


class MarketAnalysisResponse(BaseModel):
    status: str
    data_scope: dict[str, Any]
    price_difference: dict[str, Any]
    fee_difference: dict[str, Any]
    winner_frequency: dict[str, float]
    winner_stability: dict[str, Any]
    limitations: list[str]


class DataQualityResponse(BaseModel):
    status: str
    issue_count: int
    issues: list[dict[str, Any]]
    total_checks: int = 0
    checks_run: list[str] = Field(default_factory=list)
    errors: int = 0
    warnings: int = 0
    informational_findings: int = 0
    issue_breakdown_by_type: dict[str, int] = Field(default_factory=dict)
    issue_breakdown_by_severity: dict[str, int] = Field(default_factory=dict)
    affected_restaurants: list[str] = Field(default_factory=list)
    affected_platforms: list[str] = Field(default_factory=list)
    affected_locations: list[str] = Field(default_factory=list)
    affected_snapshots: list[int] = Field(default_factory=list)
    duplicate_classification_counts: dict[str, int] = Field(default_factory=dict)
    duplicate_extra_record_count: int = 0


class ItemMappingReviewRequest(BaseModel):
    status: Literal["candidate", "confirmed", "rejected"]
    match_method: str = "manual"
    confidence: float | None = None


class LabelledItemPair(BaseModel):
    restaurant: str = Field(min_length=1)
    location: str = Field(min_length=1)
    platform_a: str = Field(min_length=1)
    item_a: str = Field(min_length=1)
    platform_b: str = Field(min_length=1)
    item_b: str = Field(min_length=1)
    expected_match: StrictBool

    @field_validator("restaurant", "location", "platform_a", "item_a", "platform_b", "item_b")
    @classmethod
    def require_nonblank_pair_value(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Labeled pair values must not be blank")
        return normalized


class ItemMatchingEvaluationRequest(BaseModel):
    pairs: list[LabelledItemPair] = Field(default_factory=list)


class ItemMatchCandidateReviewRequest(BaseModel):
    restaurant: str = Field(min_length=1)
    country: str = Field(min_length=1)
    city: str = Field(min_length=1)
    location: str = Field(min_length=1)
    platform_a: str = Field(min_length=1)
    item_a: str = Field(min_length=1)
    platform_b: str = Field(min_length=1)
    item_b: str = Field(min_length=1)
    status: Literal["confirmed", "rejected"]


class CheckoutFeedbackRequest(BaseModel):
    platform: str
    restaurant: str
    location: str | None = None
    cartly_known_total: float | None = None
    actual_checkout_total: float | None = None
    difference: float | None = None
    difference_percentage: float | None = None
    reason: str | None = None


class CheckoutValidationRequest(BaseModel):
    restaurant: str = Field(min_length=1)
    country: str = Field(min_length=1)
    city: str = Field(min_length=1)
    location: str = Field(min_length=1)
    platform: str = Field(min_length=1)
    requested_items: list[BasketItemRequest] = Field(min_length=1)
    cartly_known_total: float | None = None
    actual_checkout_total: float | None = None
    checkout_timestamp: str = Field(min_length=1)
    cartly_components: dict[str, float | None] = Field(default_factory=dict)
    actual_components: dict[str, float | None] = Field(default_factory=dict)
    cartly_comparison_complete: bool = True


class CheckoutValidationRequest(BaseModel):
    restaurant: str = Field(min_length=1)
    country: str = Field(min_length=1)
    city: str = Field(min_length=1)
    location: str = Field(min_length=1)
    platform: str = Field(min_length=1)
    requested_items: list[BasketItemRequest] = Field(min_length=1)
    cartly_known_total: float | None = None
    actual_checkout_total: float | None = None
    checkout_timestamp: str = Field(min_length=1)
    cartly_components: dict[str, float | None] = Field(default_factory=dict)
    actual_components: dict[str, float | None] = Field(default_factory=dict)
    cartly_comparison_complete: bool = True


class SavedBasketRequest(BaseModel):
    basket_name: str = Field(min_length=1)
    restaurant: str = Field(min_length=1)
    country: str = Field(min_length=1)
    city: str = Field(min_length=1)
    location: str = Field(min_length=1)
    items: list[BasketItemRequest] = Field(min_length=1)
    alert_threshold_pct: float | None = None
    alert_direction: str = "lower"


def _cors_settings(value: str | None = None) -> dict[str, Any]:
    configured = os.environ.get("CORS_ORIGINS", "") if value is None else value
    origins = [origin.strip() for origin in configured.split(",") if origin.strip()]
    return {
        "allow_origins": origins,
        "allow_credentials": bool(origins),
        "allow_methods": ["*"],
        "allow_headers": ["*"],
    }


app = FastAPI(title="FoodLens API", version="1.0.0")
app.add_middleware(CORSMiddleware, **_cors_settings())


@app.middleware("http")
async def require_admin_token_for_writes(
    request: Request, call_next: Any,
) -> Response:
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return await call_next(request)
    if request.method == "POST" and request.url.path == "/cart/compare":
        return await call_next(request)

    expected_token = os.environ.get("CARTLY_ADMIN_TOKEN", "")
    if not expected_token:
        return JSONResponse(
            status_code=503,
            content={"detail": "Administrative writes are disabled until CARTLY_ADMIN_TOKEN is configured"},
        )
    supplied_token = request.headers.get("x-admin-token", "")
    if not supplied_token:
        authorization = request.headers.get("authorization", "")
        if authorization.casefold().startswith("bearer "):
            supplied_token = authorization[7:].strip()
    if not supplied_token or not secrets.compare_digest(supplied_token, expected_token):
        return JSONResponse(status_code=403, content={"detail": "A valid admin token is required"})
    return await call_next(request)


def _resolve_configured_location(
    location: str, *, country: str | None = None, city: str | None = None,
) -> dict[str, str]:
    candidates = match_configured_locations(location=location, country=country, city=city)
    if not candidates:
        raise HTTPException(status_code=404, detail="Configured location not found")
    if len(candidates) > 1:
        raise HTTPException(
            status_code=400,
            detail="Location is ambiguous; specify country and/or city.",
        )
    return candidates[0]


@app.on_event("startup")
def initialize_database() -> None:
    create_database()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/collection", response_model=CollectionSchedulerHealth)
def collection_scheduler_health() -> CollectionSchedulerHealth:
    from scheduler import collection_health

    try:
        return CollectionSchedulerHealth(**collection_health())
    except (OSError, sqlite3.Error, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Collection health is unavailable",
        ) from exc


@app.get("/market-analysis", response_model=MarketAnalysisResponse)
def market_analysis(
    restaurant: str | None = None,
    platform: str | None = None,
    country: str | None = None,
    city: str | None = None,
    location: str | None = None,
    days: int = Query(default=30, ge=1, le=365),
) -> MarketAnalysisResponse:
    return MarketAnalysisResponse(**get_market_analysis(
        restaurant=restaurant,
        platform=platform,
        country=country,
        city=city,
        location=location,
        days=days,
    ))


@app.get("/data-quality", response_model=DataQualityResponse)
def data_quality() -> DataQualityResponse:
    return DataQualityResponse(**get_data_quality_report())


@app.get("/health-report")
def overall_health_report() -> dict[str, Any]:
    return get_overall_health_report()


@app.get("/collection-health")
def collection_health(
    platform: str | None = None,
    restaurant: str | None = None,
    country: str | None = None,
    city: str | None = None,
    location: str | None = None,
) -> dict[str, Any]:
    return get_collection_health_report(
        platform=platform, restaurant=restaurant, country=country, city=city, location=location
    )


@app.get("/price-gap-analysis")
def price_gap_analysis(
    restaurant: str = Query(..., min_length=1),
    country: str = Query(..., min_length=1),
    city: str = Query(..., min_length=1),
    location: str = Query(..., min_length=1),
    platform_a: str = Query(..., min_length=1),
    platform_b: str = Query(..., min_length=1),
    days: int = Query(default=30, ge=1, le=365),
    item_limit: int = Query(default=200, ge=1, le=500),
) -> dict[str, Any]:
    try:
        return get_price_gap_analysis(
            restaurant=restaurant, country=country, city=city, location=location,
            platform_a=platform_a, platform_b=platform_b, days=days, item_limit=item_limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except sqlite3.Error as exc:
        raise HTTPException(status_code=500, detail="Price-gap analysis failed") from exc


@app.get("/collection-runs")
def collection_runs(limit: int = Query(default=50, ge=1, le=500)) -> list[dict[str, Any]]:
    return get_collection_runs(limit=limit)


@app.post("/checkout-feedback")
def checkout_feedback(request: CheckoutFeedbackRequest) -> dict[str, Any]:
    return record_checkout_feedback(
        platform=request.platform,
        restaurant=request.restaurant,
        location=request.location,
        cartly_known_total=request.cartly_known_total,
        actual_checkout_total=request.actual_checkout_total,
        difference=request.difference,
        difference_percentage=request.difference_percentage,
        reason=request.reason,
    )


@app.get("/checkout-feedback")
def checkout_feedback_summary() -> dict[str, Any]:
    return get_checkout_feedback_summary()


@app.post("/checkout-validation")
def checkout_validation(request: CheckoutValidationRequest) -> dict[str, Any]:
    try:
        return record_checkout_validation(
            restaurant=request.restaurant,
            country=request.country,
            city=request.city,
            location=request.location,
            platform=request.platform,
            requested_items=[item.model_dump() for item in request.requested_items],
            cartly_known_total=request.cartly_known_total,
            actual_checkout_total=request.actual_checkout_total,
            checkout_timestamp=request.checkout_timestamp,
            cartly_components=request.cartly_components,
            actual_components=request.actual_components,
            cartly_comparison_complete=request.cartly_comparison_complete,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/checkout-validation")
def checkout_validation_summary(
    restaurant: str | None = None,
    country: str | None = None,
    city: str | None = None,
    location: str | None = None,
    platform: str | None = None,
) -> dict[str, Any]:
    return get_checkout_validation_summary(
        restaurant=restaurant, country=country, city=city, location=location, platform=platform
    )


@app.post("/checkout-validation")
def checkout_validation(request: CheckoutValidationRequest) -> dict[str, Any]:
    try:
        return record_checkout_validation(
            restaurant=request.restaurant,
            country=request.country,
            city=request.city,
            location=request.location,
            platform=request.platform,
            requested_items=[item.model_dump() for item in request.requested_items],
            cartly_known_total=request.cartly_known_total,
            actual_checkout_total=request.actual_checkout_total,
            checkout_timestamp=request.checkout_timestamp,
            cartly_components=request.cartly_components,
            actual_components=request.actual_components,
            cartly_comparison_complete=request.cartly_comparison_complete,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/checkout-validation")
def checkout_validation_summary(
    restaurant: str | None = None,
    country: str | None = None,
    city: str | None = None,
    location: str | None = None,
    platform: str | None = None,
) -> dict[str, Any]:
    return get_checkout_validation_summary(
        restaurant=restaurant, country=country, city=city, location=location, platform=platform
    )


@app.post("/saved-baskets")
def create_saved_basket(request: SavedBasketRequest) -> dict[str, Any]:
    basket_id = save_basket(
        basket_name=request.basket_name,
        restaurant=request.restaurant,
        country=request.country,
        city=request.city,
        location=request.location,
        items=[item.model_dump() for item in request.items],
        alert_threshold_pct=request.alert_threshold_pct,
        alert_direction=request.alert_direction,
    )
    return {"basket_id": basket_id, "status": "created"}


@app.get("/saved-baskets")
def saved_baskets(
    restaurant: str | None = None,
    country: str | None = None,
    city: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> list[dict[str, Any]]:
    return list_saved_baskets(restaurant=restaurant, country=country, city=city, limit=limit)


@app.get("/saved-baskets/{basket_id}")
def saved_basket(basket_id: int) -> dict[str, Any]:
    basket = get_saved_basket(basket_id=basket_id)
    if basket is None:
        raise HTTPException(status_code=404, detail="Saved basket not found")
    return basket


@app.post("/saved-baskets/{basket_id}/compare")
def compare_saved_basket_endpoint(basket_id: int) -> dict[str, Any]:
    try:
        return compare_saved_basket(basket_id=basket_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except sqlite3.Error as exc:
        raise HTTPException(status_code=500, detail="Saved-basket comparison failed") from exc


@app.post("/saved-baskets/{basket_id}/compare")
def compare_saved_basket_endpoint(basket_id: int) -> dict[str, Any]:
    try:
        return compare_saved_basket(basket_id=basket_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except sqlite3.Error as exc:
        raise HTTPException(status_code=500, detail="Saved-basket comparison failed") from exc


@app.put("/saved-baskets/{basket_id}")
def update_saved_basket(basket_id: int, request: SavedBasketRequest) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "basket_name": request.basket_name,
        "restaurant": request.restaurant,
        "country": request.country,
        "city": request.city,
        "location": request.location,
        "items": [item.model_dump() for item in request.items],
    }
    if request.alert_threshold_pct is not None:
        payload["alert_threshold_pct"] = request.alert_threshold_pct
    payload["alert_direction"] = request.alert_direction
    return update_basket(basket_id=basket_id, **payload)


@app.delete("/saved-baskets/{basket_id}")
def delete_saved_basket(basket_id: int) -> dict[str, Any]:
    return delete_basket(basket_id=basket_id)


@app.get("/restaurant-parity")
def restaurant_parity(
    restaurant: str = Query(..., min_length=1),
    country: str = Query(..., min_length=1),
    city: str = Query(..., min_length=1),
    location: str = Query(..., min_length=1),
    limit: int = Query(default=200, ge=1, le=500),
) -> dict[str, Any]:
    return get_restaurant_parity(
        restaurant=restaurant,
        country=country,
        city=city,
        location=location,
        limit=limit,
    )


@app.get("/item-matches")
def item_matches(
    restaurant: str | None = None,
    platform: str | None = None,
    status: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> list[dict[str, Any]]:
    conn = database_module.connect_database()
    conn.row_factory = sqlite3.Row
    try:
        where = []
        values: list[Any] = []
        if restaurant:
            where.append("c.restaurant = ?")
            values.append(restaurant)
        if platform:
            where.append("m.platform = ?")
            values.append(platform)
        if status:
            where.append("m.status = ?")
            values.append(status)
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        values.append(limit)
        rows = conn.execute(
            f"""
            SELECT m.*, c.restaurant, c.canonical_name, c.normalized_name AS canonical_normalized
            FROM item_mappings m
            JOIN canonical_items c ON c.id = m.canonical_item_id
            {clause}
            ORDER BY m.updated_at DESC NULLS LAST LIMIT ?
            """,
            values,
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


@app.post("/item-matches/manual-review")
def item_mapping_manual_review(
    request: ItemMappingReviewRequest,
    mapping_id: int = Query(..., ge=1),
) -> dict[str, Any]:
    conn = database_module.connect_database()
    try:
        conn.execute(
            "UPDATE item_mappings SET status = ?, match_method = ?, confidence = ?, updated_at = ? WHERE id = ?",
            (
                request.status,
                request.match_method,
                request.confidence if request.confidence is not None else 1.0,
                datetime.now(timezone.utc).isoformat(),
                mapping_id,
            ),
        )
        conn.commit()
    finally:
        conn.close()
    return {"status": "updated", "mapping_id": mapping_id, "new_status": request.status}


@app.get("/item-matching/evaluation")
def item_matching_evaluation(
    true_positives: int = Query(default=0, ge=0),
    false_positives: int = Query(default=0, ge=0),
    false_negatives: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    return {
        "status": "unverified",
        "source": "caller_supplied_counts",
        "warning": "Arithmetic from supplied counts is not an evaluation against labeled item pairs.",
        **evaluate_item_mapping_results(
            true_positives=true_positives,
            false_positives=false_positives,
            false_negatives=false_negatives,
        ),
    }


@app.post("/item-matching/evaluation")
def evaluate_labelled_item_matching(request: ItemMatchingEvaluationRequest) -> dict[str, Any]:
    try:
        return evaluate_labelled_item_pairs([pair.model_dump() for pair in request.pairs])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/item-match-candidates")
def item_match_candidates(
    restaurant: str = Query(..., min_length=1),
    country: str = Query(..., min_length=1),
    city: str = Query(..., min_length=1),
    location: str = Query(..., min_length=1),
    limit: int = Query(default=200, ge=1, le=1000),
) -> list[dict[str, Any]]:
    return generate_item_match_candidates(
        restaurant=restaurant,
        country=country,
        city=city,
        location=location,
        limit=limit,
    )


@app.post("/item-match-candidates/review")
def review_item_match_candidate_endpoint(request: ItemMatchCandidateReviewRequest) -> dict[str, Any]:
    try:
        return review_item_match_candidate(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/platforms")
def platforms() -> list[dict[str, str | bool]]:
    return list_platforms()


@app.get("/configurations")
def configurations() -> list[dict[str, Any]]:
    return list_configurations()


@app.get("/meta/locations", response_model=list[MetaLocationResponse])
def meta_locations() -> list[MetaLocationResponse]:
    return [MetaLocationResponse(**row) for row in get_configured_locations()]


@app.get("/meta/restaurants", response_model=list[MetaRestaurantResponse])
def meta_restaurants(
    location: str = Query(..., min_length=1),
    country: str | None = Query(default=None, min_length=1),
    city: str | None = Query(default=None, min_length=1),
) -> list[MetaRestaurantResponse]:
    resolved = _resolve_configured_location(location, country=country, city=city)
    rows = get_configured_restaurants(
        location=resolved["location"], country=resolved["country"], city=resolved["city"],
    )
    return [MetaRestaurantResponse(**row) for row in rows]


@app.get("/meta/summary", response_model=MetaSummaryResponse)
def meta_summary() -> MetaSummaryResponse:
    return MetaSummaryResponse(**get_meta_summary())


@app.get(
    "/menu",
    response_model=MenuResponse,
    description=(
        "Returns the newest exact-location snapshot per configured platform. Limit applies "
        "per platform (default 50, maximum 100). Closed, failed, empty, and invalid newest "
        "snapshots return no items and never fall back to older menus."
    ),
)
def menu(
    restaurant: str = Query(..., min_length=1),
    location: str = Query(..., min_length=1),
    platform: str | None = Query(default=None, min_length=1),
    q: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    country: str | None = Query(default=None, min_length=1),
    city: str | None = Query(default=None, min_length=1),
) -> MenuResponse:
    resolved = _resolve_configured_location(location, country=country, city=city)
    restaurants = get_configured_restaurants(
        location=resolved["location"], country=resolved["country"], city=resolved["city"],
    )
    matches = [
        row for row in restaurants
        if row["restaurant_id"].casefold() == restaurant.casefold()
    ]
    restaurant_ids = {row["restaurant_id"] for row in matches}
    if not restaurant_ids:
        raise HTTPException(status_code=404, detail="Restaurant not found at the requested location")
    if len(restaurant_ids) > 1:
        raise HTTPException(status_code=400, detail="Restaurant identifier is ambiguous at the requested location")
    restaurant_id = next(iter(restaurant_ids))
    configured_platforms = get_configured_restaurant_platforms(
        restaurant=restaurant_id, country=resolved["country"], city=resolved["city"],
        location=resolved["location"],
    )
    if platform is not None:
        selected_platform = next(
            (name for name in configured_platforms if name.casefold() == platform.casefold()),
            None,
        )
        if selected_platform is None:
            raise HTTPException(
                status_code=404,
                detail=f"Platform '{platform}' is not configured for this restaurant and location",
            )
        configured_platforms = [selected_platform]

    platform_results = get_current_menu(
        restaurant=restaurant_id,
        country=resolved["country"], city=resolved["city"],
        location=resolved["location"], platforms=configured_platforms,
        query=q.strip() if q and q.strip() else None, limit=limit,
    )
    response_platforms = []
    for result in platform_results:
        item_rows = [
            MenuItemResponse(
                **item,
                platform=result["platform"],
                restaurant=restaurant_id,
                location=resolved["location"],
                checked_at=result["checked_at"],
                status=result["status"],
                freshness_status=result["freshness_status"],
                freshness_label=result["freshness_label"],
            )
            for item in result["items"]
        ]
        response_platforms.append(MenuPlatformStateResponse(
            **{
                key: value for key, value in result.items()
                if key not in {"items", "restaurant", "location"}
            },
            restaurant=restaurant_id,
            location=resolved["location"],
            items=item_rows,
        ))
    return MenuResponse(
        restaurant=restaurant_id, restaurant_id=restaurant_id,
        location=resolved["location"], country=resolved["country"], city=resolved["city"],
        q=q, limit=limit, limit_scope="per_platform", platforms=response_platforms,
    )


@app.get(
    "/compare",
    response_model=ComparisonResponse,
    description=(
        "Compares the current item price only when country, city, and exact configured "
        "location are supplied. Without all three, results are empty with status "
        "market_and_location_required; results include source freshness."
    ),
)
def compare(
    restaurant: str,
    item: str,
    city: str | None = None,
    country: str | None = None,
    location: str | None = None,
) -> ComparisonResponse:
    return ComparisonResponse(**compare_latest(
        restaurant=restaurant,
        item=item,
        city=city,
        country=country,
        location=location,
    ))


@app.get(
    "/compare-menu",
    response_model=MenuComparisonResponse,
    description="Current menu results are location-scoped; items are capped by item_limit (default 200, maximum 500).",
)
def compare_menu(
    restaurant: str = Query(..., min_length=1),
    country: str = Query(..., min_length=1),
    city: str = Query(..., min_length=1),
    location: str = Query(..., min_length=1),
    item_limit: int = Query(default=200, ge=1, le=500),
) -> MenuComparisonResponse:
    return MenuComparisonResponse(**compare_menus(
        restaurant=restaurant,
        country=country,
        city=city,
        location=location,
        limit=item_limit,
    ))


@app.get(
    "/menu-parity",
    response_model=MenuParityResponse,
    description=(
        "Compares latest valid full-menu snapshots after exact requested-location "
        "filtering. Usable items have positive finite prices and are not marked "
        "unavailable; exact normalized names are used. parity_score is shared usable "
        "items divided by the union of usable items, multiplied by 100. Menu parity "
        "describes catalog overlap, not completeness of any user basket."
    ),
)
def menu_parity(
    restaurant: str = Query(..., min_length=1),
    country: str = Query(..., min_length=1),
    city: str = Query(..., min_length=1),
    location: str = Query(..., min_length=1),
) -> MenuParityResponse:
    """Return exact-name menu overlap; a missing platform yields a partial result."""
    try:
        result = compare_menu_parity(
            restaurant=restaurant,
            country=country,
            city=city,
            location=location,
        )
    except sqlite3.Error as exc:
        raise HTTPException(status_code=500, detail="Menu parity lookup failed") from exc
    result.pop("valid_platform_count")
    if all(platform["status"] == "no_data" for platform in result["platforms"]):
        raise HTTPException(
            status_code=404,
            detail="No valid full-menu snapshot exists for the requested restaurant and location",
        )
    return MenuParityResponse(**result)


@app.get(
    "/price-history",
    response_model=PriceHistoryResponse,
    description=(
        "Returns exact normalized item observations from full-menu snapshots only, "
        "filtered by restaurant, platform, market, and normalized location. Statistics "
        "use valid positive prices from the requested rolling day window; price_change "
        "is the latest historical observation minus the window average. current_price "
        "is populated only when the newest collection confirms that item is currently "
        "available. History is limited to the newest requested observations."
    ),
)
def menu_price_history(
    restaurant: str = Query(..., min_length=1),
    platform: str = Query(..., min_length=1),
    country: str = Query(..., min_length=1),
    city: str = Query(..., min_length=1),
    location: str = Query(..., min_length=1),
    item: str = Query(..., min_length=1),
    days: int = Query(default=30, ge=1, le=90),
    limit: int = Query(default=200, ge=1, le=500),
) -> PriceHistoryResponse:
    """Return location-isolated historical menu prices and window statistics."""
    try:
        result = get_menu_price_history(
            restaurant=restaurant,
            platform=platform,
            country=country,
            city=city,
            location=location,
            item=item,
            days=days,
            limit=limit,
        )
    except sqlite3.Error as exc:
        raise HTTPException(status_code=500, detail="Price history lookup failed") from exc
    if result is None:
        raise HTTPException(
            status_code=404,
            detail="No valid price history exists for the requested item and location",
        )
    return PriceHistoryResponse(**result)


@app.get(
    "/deal-intelligence",
    response_model=DealIntelligenceResponse,
    description=(
        "Classifies current menu price against real exact-location full-menu history. "
        "At least three observations are required for a deal claim. Thresholds are "
        "great_deal at least 10% below the historical average, good_deal at least 5% "
        "below, above_average at least 5% above, and normal otherwise. Fewer than three "
        "observations yields insufficient_history. Promotional discount fields are not "
        "used as historical deal evidence; stale observations lower confidence."
    ),
)
def deal_intelligence(
    restaurant: str = Query(..., min_length=1),
    platform: str = Query(..., min_length=1),
    country: str = Query(..., min_length=1),
    city: str = Query(..., min_length=1),
    location: str = Query(..., min_length=1),
    item: str = Query(..., min_length=1),
    days: int = Query(default=30, ge=1, le=90),
) -> DealIntelligenceResponse:
    """Return a deterministic historical-price classification, not a promo claim."""
    try:
        result = get_deal_intelligence(
            restaurant=restaurant,
            platform=platform,
            country=country,
            city=city,
            location=location,
            item=item,
            days=days,
        )
    except sqlite3.Error as exc:
        raise HTTPException(status_code=500, detail="Deal intelligence lookup failed") from exc
    return DealIntelligenceResponse(**result)


@app.get(
    "/competitive-price",
    response_model=CompetitivePriceResponse,
    description=(
        "Compares exact normalized item prices from the latest valid full menu at the "
        "requested location. Only platforms carrying the same item are comparable; "
        "market average and price differences use those exact matches only. Top-level "
        "price_difference_percentage is relative to the higher matching price (savings "
        "versus that alternative); per-platform difference_from_cheapest_pct is relative "
        "to the cheapest matching price. Absent alternatives do not produce a market comparison."
    ),
)
def competitive_price(
    restaurant: str = Query(..., min_length=1),
    country: str = Query(..., min_length=1),
    city: str = Query(..., min_length=1),
    location: str = Query(..., min_length=1),
    item: str = Query(..., min_length=1),
) -> CompetitivePriceResponse:
    """Return location-isolated exact-item price positioning across platforms."""
    try:
        result = get_competitive_price(
            restaurant=restaurant,
            country=country,
            city=city,
            location=location,
            item=item,
        )
    except sqlite3.Error as exc:
        raise HTTPException(status_code=500, detail="Competitive price lookup failed") from exc
    if (
        not any(platform["available"] for platform in result["platforms"])
        and all(platform["current_availability"] == "no_data" for platform in result["platforms"])
    ):
        raise HTTPException(
            status_code=404,
            detail="No matching priced menu item exists at the requested location",
        )
    return CompetitivePriceResponse(**result)


@app.get(
    "/menu-intelligence",
    response_model=MenuIntelligenceResponse,
    description=(
        "Summarizes observed full-menu price gaps, platform-only items, and category "
        "counts for the exact restaurant location. Opportunities report only measured "
        "coverage or price differences; parity is shared usable items divided by the "
        "union of usable items. No popularity, demand, or profitability is inferred."
    ),
)
def menu_intelligence(
    restaurant: str = Query(..., min_length=1),
    country: str = Query(..., min_length=1),
    city: str = Query(..., min_length=1),
    location: str = Query(..., min_length=1),
    limit: int = Query(default=50, ge=1, le=200),
) -> MenuIntelligenceResponse:
    """Return evidence-based menu gaps without demand or popularity claims."""
    try:
        result = get_menu_intelligence(
            restaurant=restaurant,
            country=country,
            city=city,
            location=location,
            limit=limit,
        )
    except sqlite3.Error as exc:
        raise HTTPException(status_code=500, detail="Menu intelligence lookup failed") from exc
    if (
        not any(platform["available"] for platform in result["platforms"])
        and all(platform["status"] == "no_data" for platform in result["platforms"])
    ):
        raise HTTPException(
            status_code=404,
            detail="No valid full-menu snapshot exists for the requested restaurant and location",
        )
    return MenuIntelligenceResponse(**result)


@app.post(
    "/cart/compare",
    response_model=BasketComparisonResponse,
    description=(
        "Compares an exact requested basket against each platform's latest full menu "
        "at the requested location. item_subtotal includes matched requested items only. "
        "Delivery fees are address-dependent and are excluded from known_total. The "
        "service_fee_estimate is an explicitly unverified prepaid estimate and is excluded "
        "from known_total; cash handling fees are also excluded. NULL discounts and taxes "
        "remain unknown, never zero. estimated_total is NULL. Incomplete baskets cannot win. "
        "Winners use the same observed non-delivery cost components across complete platforms. "
        "Freshness bands are fresh (<15 min), recent (<60 min), aging (up to 24 hr), "
        "and stale (>24 hr). should_refresh becomes true at the configurable 24-hour "
        "default threshold or when collection time is unavailable; it does not run a "
        "collector. Confidence is deterministic: fresh, complete comparable known-cost "
        "results may be high; partial known-cost/freshness information is medium; "
        "subtotal-only, incomplete, or stale comparisons are low. Cartly Score weights "
        "are price 40, completeness 20, freshness 15, rating 10, ETA 10, and fee "
        "transparency 5. Only observed component scores earn weight; missing signals "
        "remain null and incomplete baskets are ineligible for best-overall selection. "
        "current_availability and freshness reflect the newest snapshot or collection attempt, "
        "including empty, closed, and failed states."
    ),
)
def compare_cart(request: BasketComparisonRequest) -> BasketComparisonResponse:
    """Return basket item subtotals and known costs, not final checkout totals.

    Missing items make a platform partial. Delivery is address-dependent;
    estimated service and cash fees are not included in known_total.
    Only complete baskets compete, and savings requires at least two comparable
    complete baskets.
    """
    try:
        result = compare_basket(**request.model_dump())
    except sqlite3.Error as exc:
        raise HTTPException(
            status_code=500,
            detail="Basket comparison failed",
        ) from exc
    result.pop("available_platform_count")
    return BasketComparisonResponse(**result)


@app.get(
    "/history",
    response_model=list[HistoryRow],
    description="Historical prices require country, city, and location; results are isolated to that exact configured context.",
)
def history(
    restaurant: str,
    item: str,
    country: str = Query(..., min_length=1),
    city: str = Query(..., min_length=1),
    location: str = Query(..., min_length=1),
    platform: str | None = None,
    days: int = Query(default=30, ge=1, le=3650),
    limit: int = Query(default=200, ge=1, le=1000),
) -> list[HistoryRow]:
    rows = get_price_history(
        restaurant=restaurant,
        item=item,
        country=country,
        city=city,
        location=location,
        platform=platform,
        days=days,
        limit=limit,
    )
    return [HistoryRow(**row) for row in rows]


@app.get("/analytics", response_model=AnalyticsResponse)
def analytics(limit: int = Query(default=500, ge=1, le=1000)) -> AnalyticsResponse:
    return AnalyticsResponse(**get_analytics(limit=limit))


@app.get("/analytics/parity")
def analytics_parity(
    restaurant: str = Query(..., min_length=1),
    country: str = Query(..., min_length=1),
    city: str = Query(..., min_length=1),
    location: str = Query(..., min_length=1),
) -> dict[str, Any]:
    from analytics import get_menu_parity

    try:
        return get_menu_parity(
            restaurant=restaurant,
            country=country,
            city=city,
            location=location,
        )
    except sqlite3.Error as exc:
        raise HTTPException(status_code=500, detail="Parity analytics lookup failed") from exc


@app.get("/snapshots")
def snapshots(
    platform: str | None = None,
    country: str | None = None,
    restaurant: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict[str, Any]]:
    return list_snapshots(
        platform=platform,
        country=country,
        restaurant=restaurant,
        limit=limit,
    )


@app.get("/snapshots/{snapshot_id}")
def snapshot(
    snapshot_id: int,
    item_limit: int = Query(default=1000, ge=1, le=5000),
) -> dict[str, Any]:
    result = get_snapshot(snapshot_id, item_limit=item_limit)
    if result is None:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return result


@app.post("/collections", response_model=CollectionResponse, status_code=201)
def collect(request: CollectionRequest) -> CollectionResponse:
    try:
        collector = get_collector(request.platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    started_at = datetime.now(timezone.utc).isoformat()
    try:
        result = collector.collect(**request.model_dump())
        data = result.to_dict()
        database_module.validate_collection_data(data)
    except Exception as exc:
        completed_at = datetime.now(timezone.utc).isoformat()
        record_collection_run(
            platform=request.platform, country=request.country, city=request.city,
            restaurant=request.restaurant, location=request.location,
            started_at=started_at, completed_at=completed_at,
            duration_seconds=(datetime.fromisoformat(completed_at) - datetime.fromisoformat(started_at)).total_seconds(),
            status="failed", snapshot_id=None, items_collected=0, error_message=str(exc),
        )
        raise HTTPException(status_code=502, detail=f"Collection failed: {exc}") from exc

    data.update(
        platform=request.platform,
        country=request.country,
        city=request.city,
        restaurant=request.restaurant,
    )
    snapshot_id = save_data(data, location=request.location)
    quality = database_module.get_snapshot_collection_quality(snapshot_id)
    if quality is None:
        raise HTTPException(status_code=500, detail="Saved collection snapshot could not be read")
    if quality["valid_item_count"] == 0 and quality["rejected_item_count"] > 0:
        run_status = "failed"
        error_message = "Collection produced no valid menu items"
    elif quality["completeness_status"] == "partial":
        run_status = "partial"
        error_message = quality["completeness_reason"] or "Collection produced a partial menu"
    else:
        run_status = "success"
        error_message = None
    if run_status == "partial":
        data["menu_status"] = "collection_partial"
    completed_at = datetime.now(timezone.utc).isoformat()
    record_collection_run(
        platform=request.platform, country=request.country, city=request.city,
        restaurant=request.restaurant, location=request.location,
        started_at=started_at, completed_at=completed_at,
        duration_seconds=(datetime.fromisoformat(completed_at) - datetime.fromisoformat(started_at)).total_seconds(),
        status=run_status, snapshot_id=snapshot_id,
        items_collected=quality["valid_item_count"], error_message=error_message,
    )
    if run_status == "failed":
        raise HTTPException(status_code=502, detail=error_message)
    return CollectionResponse(snapshot_id=snapshot_id, data=data)