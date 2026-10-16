import re
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx

from collectors.base import BaseCollector, CollectorParseError
from collectors.pricing import parse_menu_price, parse_source_number
from models import CollectionResult, Item, MenuItem


CATALOG_ENDPOINT = (
    "https://food.noon.com/uae-en/_svc/mp-food-api-catalog/api/"
    "canonical-zone/{zone}/"
)
GUEST_RESTAURANT_ENDPOINT = (
    "https://food.noon.com/_svc/mp-food-api-mpnoon/consumer/restaurant/"
    "outlet/details/guest"
)
PRECISION = 10_000_000
ZONE_COORDINATES = {
    "dubai silicon oasis": (25.0920, 55.1530),
    "discovery gardens": (25.0352571, 55.1454134),
    "al karama": (25.242223, 55.305696),
    "karama": (25.242223, 55.305696),
    "deira": (25.268894702878118, 55.3168781711636),
}
HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Content-Type": "application/json",
    "x-locale": "en-ae",
    "x-mp": "noon",
    "x-experience": "food",
    "x-platform": "web",
    "Connection": "close",
}


def _normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


def _outlet_code(url: str) -> str:
    query_value = parse_qs(urlparse(url).query).get("outlet_code", [None])[0]
    if query_value:
        return query_value
    match = re.search(r"/outlet/([^/?#]+)", urlparse(url).path, re.IGNORECASE)
    if match:
        return match.group(1)
    raise RuntimeError("No Noon outlet code was found in the configured public URL")


def _find_item_price(menu_items: list[dict[str, Any]], target_name: str) -> float | str | None:
    target = _normalize_name(target_name)
    fallback_price: float | None = None
    for menu_item in menu_items:
        if _normalize_name(menu_item.get("name", "")) == target:
            price = menu_item.get("price")
            listing_price = menu_item.get("listingPrice")
            if price is not None and str(price).strip():
                return parse_menu_price(price)
            if listing_price is not None:
                fallback_price = parse_menu_price(listing_price)
    return fallback_price


def _source_open_status(data: dict[str, Any]) -> bool | None:
    for key in ("isOpen", "is_open", "storeOpen", "store_open"):
        value = data.get(key)
        if isinstance(value, bool):
            return value
        if isinstance(value, int) and value in (0, 1):
            return bool(value)
    status = data.get("status")
    if isinstance(status, str):
        normalized = status.strip().casefold()
        if normalized in {"closed", "unavailable", "not available"}:
            return False
        if normalized in {"open", "available"}:
            return True
    return None


def _zone_from_location(location: str) -> str:
    if location.strip().lower() in ZONE_COORDINATES:
        return location.strip()
    raise RuntimeError(f"No Noon public coordinates configured for location '{location}'")


def _address_matches_location(address: str | None, location: str) -> bool:
    if not address:
        return False
    normalized_location = _normalize_name(location)
    if normalized_location.startswith("al "):
        normalized_location = normalized_location[3:]
    if not normalized_location:
        return False
    if re.search(
        rf"\b{re.escape(normalized_location)}\b",
        _normalize_name(address),
    ):
        return True
    aliases = {
        "dubai silicon oasis": ("واحة دبي السيليكون",),
    }
    return any(alias in address for alias in aliases.get(normalized_location, ()))


def _get_guest_data(outlet_code: str, latitude: float, longitude: float) -> dict[str, Any]:
    body = {
        "addressLat": round(latitude * PRECISION),
        "addressLng": round(longitude * PRECISION),
        "deliveryType": "default",
        "outletCode": outlet_code,
    }
    last_error: Exception | None = None
    for _ in range(3):
        try:
            response = httpx.post(
                GUEST_RESTAURANT_ENDPOINT,
                headers={**HEADERS, "x-visitor-id": "foodlens-collector"},
                json=body,
                timeout=60,
            )
            response.raise_for_status()
            try:
                payload = response.json()
            except ValueError as exc:
                raise CollectorParseError("Noon guest restaurant response was malformed JSON") from exc
            if not isinstance(payload, dict):
                raise CollectorParseError("Noon guest restaurant response was not a JSON object")
            data = payload.get("data", {})
            if payload.get("status") != "success" or not data:
                raise RuntimeError(
                    "Noon guest restaurant response did not contain restaurant data"
                )
            if not isinstance(data, dict):
                raise CollectorParseError("Noon guest restaurant data was not a JSON object")
            return data
        except CollectorParseError:
            raise
        except (httpx.HTTPError, RuntimeError) as exc:
            last_error = exc
    raise RuntimeError(f"Noon guest restaurant request failed: {last_error}")


def _get_catalog(zone: str, outlet_code: str) -> dict[str, Any] | None:
    url = CATALOG_ENDPOINT.format(zone=zone.replace(" ", "%20"))
    catalog_headers = {
        key: value for key, value in HEADERS.items() if key != "Content-Type"
    }
    catalog_headers["x-visitor-id"] = "foodlens-collector"
    last_error: Exception | None = None
    for _ in range(3):
        try:
            response = httpx.get(url, headers=catalog_headers, timeout=90)
            response.raise_for_status()
            try:
                catalog = response.json()
            except ValueError as exc:
                raise CollectorParseError("Noon catalog response was malformed JSON") from exc
            if not isinstance(catalog, dict) or not isinstance(catalog.get("results", []), list):
                raise CollectorParseError("Noon catalog response had an unexpected structure")
            record = next(
                (
                    result
                    for result in catalog.get("results", [])
                    if result.get("outletCode") == outlet_code
                ),
                None,
            )
            if record is None:
                return None
            return record
        except CollectorParseError:
            raise
        except (httpx.HTTPError, RuntimeError) as exc:
            last_error = exc
    raise RuntimeError(f"Noon catalog request failed: {last_error}")


class NoonCollector(BaseCollector):
    def collect(
        self,
        *,
        platform: str,
        country: str,
        city: str,
        restaurant: str,
        location: str,
        url: str,
        items: list[str],
    ) -> CollectionResult:
        outlet_code = _outlet_code(url)
        zone = _zone_from_location(location)
        latitude, longitude = ZONE_COORDINATES[zone.lower()]

        catalog_record = _get_catalog(zone, outlet_code)

        data = _get_guest_data(outlet_code, latitude, longitude)
        if catalog_record is None and (
            _normalize_name(data.get("name") or "") != _normalize_name(restaurant)
            or not _address_matches_location(data.get("address"), location)
        ):
            raise RuntimeError(
                "Noon guest restaurant did not match the requested restaurant and location"
            )

        store_open = _source_open_status(data)
        menu_data = data.get("menu")
        if menu_data is None and store_open is False:
            menu_items = []
            categories_data = []
        elif not isinstance(menu_data, dict):
            raise CollectorParseError("Noon menu payload was missing or malformed")
        elif not isinstance(menu_data.get("items"), list):
            if menu_data.get("items") is None and store_open is False:
                menu_items = []
                categories_data = menu_data.get("categories", [])
            else:
                raise CollectorParseError("Noon menu.items was missing or malformed")
        else:
            menu_items = menu_data["items"]
            categories_data = menu_data.get("categories", [])
            if not isinstance(categories_data, list):
                raise CollectorParseError("Noon menu.categories was malformed")
        if any(not isinstance(menu_item, dict) for menu_item in menu_items):
            raise CollectorParseError("Noon menu.items contained a malformed record")
        categories = {
            category.get("categoryCode"): category.get("name")
            for category in categories_data
            if isinstance(category, dict) and category.get("categoryCode")
        }
        collected_items = [
            Item(name=item_name, price_aed=_find_item_price(menu_items, item_name))
            for item_name in items
        ]
        full_menu = []
        for menu_item in menu_items:
            if menu_item.get("itemType") != "main":
                continue
            raw_price = menu_item.get("price")
            if raw_price is None or not str(raw_price).strip():
                raw_price = menu_item.get("listingPrice")
            full_menu.append(MenuItem(
                name=str(menu_item.get("name") or ""),
                price_aed=parse_menu_price(raw_price),
                category=categories.get(menu_item.get("categoryCode")),
                available=(not menu_item["isOos"] if "isOos" in menu_item else None),
                platform_item_id=menu_item.get("itemCode"),
            ))

        discounts = data.get("discounts") or []
        flat_discounts = [
            discount.get("configs", {}).get("flat")
            for discount in discounts
            if discount.get("configs", {}).get("flat") is not None
        ]

        return CollectionResult(
            platform=platform,
            country=country,
            city=city,
            restaurant=data.get("name") or (catalog_record or {}).get("name") or restaurant,
            location=data.get("address") or location,
            rating=data.get("ratingScore"),
            items=collected_items,
            menu_items=full_menu,
            delivery_fee_aed=data.get("deliveryFee"),
            service_fee_aed=None,
            discount_aed=parse_source_number(flat_discounts[0]) if flat_discounts else None,
            eta_minutes=(
                str(data["minutesToDeliver"])
                if data.get("minutesToDeliver") is not None
                else (catalog_record or {}).get("delivery", {}).get("time")
            ),
            store_open=store_open,
            restaurant_status=(str(data["status"]) if data.get("status") is not None else None),
            raw_status=(str(data["status"]) if data.get("status") is not None else None),
            menu_status=("closed" if not full_menu and store_open is False else "empty" if not full_menu else "available"),
        )