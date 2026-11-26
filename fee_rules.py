"""Unverified service-fee estimates from the user-observed platform rules."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


@dataclass(frozen=True)
class ServiceFeeRule:
    platform: str
    rate: Decimal
    minimum: Decimal
    maximum: Decimal
    source: str
    observed_on: str
    verified: bool = False
    assumes_prepaid: bool = True

    @property
    def rule(self) -> str:
        return (
            f"{self.rate * 100}% of items subtotal before discounts, "
            f"clamped to AED {self.minimum:.2f}–{self.maximum:.2f}"
        )

    def as_dict(self) -> dict[str, object]:
        return {
            "rule": self.rule,
            "rate": float(self.rate),
            "minimum": float(self.minimum),
            "maximum": float(self.maximum),
            "source": self.source,
            "observed_on": self.observed_on,
            "verified": self.verified,
            "verification_status": "verified" if self.verified else "unverified",
            "assumes_prepaid": self.assumes_prepaid,
        }


_OBSERVED_SOURCE = "Observed by the author in the app on 2026-11-26"
_OBSERVED_ON = "2026-11-26"

SERVICE_FEE_RULES = {
    "talabat": ServiceFeeRule(
        platform="Talabat",
        rate=Decimal("0.05"),
        minimum=Decimal("0.90"),
        maximum=Decimal("4.50"),
        source=_OBSERVED_SOURCE,
        observed_on=_OBSERVED_ON,
    ),
    "noon food": ServiceFeeRule(
        platform="Noon Food",
        rate=Decimal("0.05"),
        minimum=Decimal("1.90"),
        maximum=Decimal("4.90"),
        source=_OBSERVED_SOURCE,
        observed_on=_OBSERVED_ON,
    ),
}

CASH_HANDLING_FEES = {
    "talabat": (
        None,
        "No cash handling fee was reported; cash fees are excluded from totals.",
    ),
    "noon food": (
        2.0,
        "AED 2.00 applies only to cash payments and is excluded from totals and estimates.",
    ),
}


def _platform_key(platform: str) -> str:
    key = platform.strip().casefold()
    if key not in SERVICE_FEE_RULES:
        raise ValueError(f"No service-fee rule is configured for platform: {platform}")
    return key


def estimate_service_fee(platform: str, items_subtotal: float | Decimal | None) -> float | None:
    """Estimate a prepaid service fee; never include delivery or cash fees."""
    rule = SERVICE_FEE_RULES[_platform_key(platform)]
    if items_subtotal is None:
        return None
    try:
        subtotal = Decimal(str(items_subtotal))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("items_subtotal must be a finite non-negative amount") from exc
    if not subtotal.is_finite() or subtotal < 0:
        raise ValueError("items_subtotal must be a finite non-negative amount")
    amount = min(max(subtotal * rule.rate, rule.minimum), rule.maximum)
    return float(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def service_fee_basis(platform: str) -> dict[str, object]:
    return SERVICE_FEE_RULES[_platform_key(platform)].as_dict()


def cash_handling_fee(platform: str) -> tuple[float | None, str]:
    key = platform.strip().casefold()
    try:
        return CASH_HANDLING_FEES[key]
    except KeyError as exc:
        raise ValueError(f"No cash-handling rule is configured for platform: {platform}") from exc
