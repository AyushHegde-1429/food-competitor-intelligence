import math
import re
from typing import Any


_CURRENCY_PREFIX = re.compile(r"^(?:AED|DHS?\.?)\s*", re.IGNORECASE)
_CURRENCY_SUFFIX = re.compile(r"\s*(?:AED|DHS?\.?)$", re.IGNORECASE)
_NUMBER = re.compile(r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+")


def parse_source_number(value: Any) -> float | None:
    """Parse a complete numeric source value; never salvage a substring."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).strip()
    if not text:
        return None
    text = _CURRENCY_PREFIX.sub("", text, count=1)
    text = _CURRENCY_SUFFIX.sub("", text, count=1).strip()
    if not re.fullmatch(rf"[+-]?(?:{_NUMBER.pattern})", text):
        return None
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return None


def parse_menu_price(value: Any) -> float | str | None:
    """Keep malformed source values inspectable instead of converting them."""
    parsed = parse_source_number(value)
    if parsed is not None:
        return parsed if math.isfinite(parsed) else str(value)
    if value is None:
        return None
    raw = str(value).strip()
    return raw or None


def is_valid_positive_price(value: Any) -> bool:
    parsed = parse_source_number(value)
    return parsed is not None and math.isfinite(parsed) and parsed > 0
