import json
import re
from typing import Any

import httpx

from collectors.base import BaseCollector, CollectorParseError
from collectors.pricing import parse_menu_price, parse_source_number
from models import CollectionResult, Item, MenuItem

NEXT_DATA_PATTERN = re.compile(
    r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
    re.DOTALL,
)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def _parse_float(value: Any) -> float | None:
    return parse_source_number(value)


def _source_open_status(restaurant_data: dict[str, Any]) -> bool | None:
    for key in ("isOpen", "is_open", "storeOpen", "store_open"):
        value = restaurant_data.get(key)
        if isinstance(value, bool):
            return value
        if isinstance(value, int) and value in (0, 1):
            return bool(value)
    status = restaurant_data.get("status")
    if isinstance(status, str):
        normalized = status.strip().casefold()
        if normalized in {"closed", "unavailable", "not available"}:
            return False
        if normalized in {"open", "available"}:
            return True
    return None


def _normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


def _find_item_price(menu_items: list[dict[str, Any]], target_name: str) -> float | str | None:
    normalized_target = _normalize_name(target_name)
    for menu_item in menu_items:
        if _normalize_name(menu_item.get("name", "")) == normalized_target:
            return parse_menu_price(menu_item.get("price"))
    return None


def _extract_next_data(html: str) -> dict[str, Any]:
    match = NEXT_DATA_PATTERN.search(html)
    if not match:
        raise CollectorParseError("Talabat page did not contain __NEXT_DATA__ (page structure may have changed)")
    try:
        payload = json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        raise CollectorParseError("Talabat __NEXT_DATA__ was malformed JSON") from exc
    if not isinstance(payload, dict):
        raise CollectorParseError("Talabat __NEXT_DATA__ was not a JSON object")
    return payload


class TalabatCollector(BaseCollector):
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
        response = httpx.get(
            url,
            headers=DEFAULT_HEADERS,
            follow_redirects=True,
            timeout=30,
        )
        response.raise_for_status()

        page_data = _extract_next_data(response.text)
        props = page_data.get("props")
        page_props = props.get("pageProps") if isinstance(props, dict) else None
        menu_state = page_props.get("initialMenuState") if isinstance(page_props, dict) else None
        if not isinstance(menu_state, dict):
            raise CollectorParseError("Talabat initialMenuState was missing or malformed")
        restaurant_data = menu_state.get("restaurant", {})

        if not isinstance(restaurant_data, dict) or not restaurant_data:
            raise CollectorParseError("Talabat page loaded but restaurant data was missing or malformed")
        store_open = _source_open_status(restaurant_data)
        menu_data = menu_state.get("menuData")
        if not isinstance(menu_data, dict):
            if store_open is False:
                menu_items = []
            else:
                raise CollectorParseError("Talabat menuData was missing or malformed")
        elif not isinstance(menu_data.get("items"), list):
            if menu_data.get("items") is None and store_open is False:
                menu_items = []
            else:
                raise CollectorParseError("Talabat menuData.items was missing or malformed")
        else:
            menu_items = menu_data["items"]
        if any(not isinstance(menu_item, dict) for menu_item in menu_items):
            raise CollectorParseError("Talabat menuData.items contained a malformed record")

        collected_items = [
            Item(name=item_name, price_aed=_find_item_price(menu_items, item_name))
            for item_name in items
        ]
        full_menu = [
            MenuItem(
                name=str(menu_item.get("name") or ""),
                price_aed=parse_menu_price(menu_item.get("price")),
                category=menu_item.get("sectionName"),
                available=(
                    not menu_item["isOos"]
                    if "isOos" in menu_item
                    else None
                ),
                platform_item_id=(
                    str(menu_item["id"]) if menu_item.get("id") is not None else None
                ),
            )
            for menu_item in menu_items
        ]

        delivery_fee = _parse_float(restaurant_data.get("deliveryFee"))
        discount_text = (restaurant_data.get("discountText") or "").strip()
        promotion_text = (restaurant_data.get("promotionText") or "").strip()
        discount = _parse_float(discount_text or promotion_text)

        avg_delivery_time = (restaurant_data.get("avgDeliveryTime") or "").strip()
        eta = avg_delivery_time if avg_delivery_time and avg_delivery_time != "0 mins" else None

        return CollectionResult(
            platform=platform,
            country=country,
            city=city,
            restaurant=restaurant_data.get("name") or restaurant,
            location=restaurant_data.get("areaName") or location,
            rating=_parse_float(restaurant_data.get("rate")),
            items=collected_items,
            menu_items=full_menu,
            delivery_fee_aed=delivery_fee,
            service_fee_aed=None,  # Only shown at checkout, not on menu page
            discount_aed=discount,
            eta_minutes=eta,
            store_open=store_open,
            restaurant_status=(str(restaurant_data["status"]) if restaurant_data.get("status") is not None else None),
            raw_status=(str(restaurant_data["status"]) if restaurant_data.get("status") is not None else None),
            menu_status=("closed" if not full_menu and store_open is False else "empty" if not full_menu else "available"),
        )
