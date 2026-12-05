#!/usr/bin/env python3
"""Summarize filled Cartly basket-validation CSV observations."""

from __future__ import annotations

import argparse
import csv
import math
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from statistics import median
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fee_rules import SERVICE_FEE_RULES, estimate_service_fee
from scripts.export_basket import CSV_COLUMNS


DEFAULT_OUTPUT = PROJECT_ROOT / "docs" / "validation" / "results_summary.md"
WILSON_Z = 1.959963984540054
UAE_LOCAL_TZ = timezone(timedelta(hours=4))
NOT_FOUND_PATTERNS = (
    "not found in app",
    "unavailable in app",
    "not available in app",
    "app item unavailable",
    "item unavailable in app",
)
INCOMPLETE_CARTLY_PLATFORM_NOTE = "incomplete on this platform in cartly"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyze a filled basket-validation CSV and write a Markdown summary."
    )
    parser.add_argument("filled_csv", type=Path)
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Summary output path (default: {DEFAULT_OUTPUT})",
    )
    return parser.parse_args()


def _decimal(value: str | None, *, field: str, line: int) -> Decimal | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        number = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"line {line}: {field} is not a valid number: {text!r}") from exc
    if not number.is_finite():
        raise ValueError(f"line {line}: {field} must be finite")
    return number


def _parse_time(value: str | None, *, field: str, line: int) -> datetime | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        result = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"line {line}: {field} must be an ISO date/time: {text!r}") from exc
    if result.tzinfo is None:
        result = result.replace(tzinfo=UAE_LOCAL_TZ)
    return result.astimezone(timezone.utc)


def read_validation_csv(path: Path) -> list[dict[str, Any]]:
    with path.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        fields = set(reader.fieldnames or ())
        missing_fields = [field for field in CSV_COLUMNS if field not in fields]
        if missing_fields:
            raise ValueError(
                "CSV is missing template columns: " + ", ".join(missing_fields)
            )
        rows: list[dict[str, Any]] = []
        for line, raw in enumerate(reader, start=2):
            row: dict[str, Any] = {
                key: (value or "").strip()
                for key, value in raw.items()
                if key is not None
            }
            for required in ("basket_id", "restaurant", "platform", "item"):
                if not row.get(required):
                    raise ValueError(f"line {line}: {required} must not be blank")
            row["_line"] = line
            for field in (
                "quantity",
                "cartly_unit_price",
                "app_unit_price",
                "cartly_subtotal",
                "app_subtotal",
                "app_pre_discount_subtotal",
                "cartly_service_fee_estimate",
                "app_service_fee",
                "app_delivery_fee",
                "app_discount",
                "app_tax",
                "cash_handling_fee_shown",
                "app_total",
            ):
                row[f"_{field}"] = _decimal(row.get(field), field=field, line=line)
            row["_collected_at"] = _parse_time(
                row.get("collected_at"), field="collected_at", line=line
            )
            row["_validated_at"] = _parse_time(
                row.get("validated_at"), field="validated_at", line=line
            )
            rows.append(row)
    return rows


def _platform_groups(
    rows: list[dict[str, Any]],
) -> dict[tuple[str, str], list[dict[str, Any]]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[(row["basket_id"], row["platform"].casefold())].append(row)
    return dict(groups)


def _basket_value(
    rows: list[dict[str, Any]], field: str
) -> tuple[Decimal | None, bool, int]:
    values = {row[f"_{field}"] for row in rows if row[f"_{field}"] is not None}
    if len(values) > 1:
        return None, True, sum(row[f"_{field}"] is None for row in rows)
    if not values:
        return None, False, len(rows)
    return next(iter(values)), False, sum(row[f"_{field}"] is None for row in rows)


def _blank_source_rows(
    groups: dict[tuple[str, str], list[dict[str, Any]]],
    platform_key: str,
    fields: tuple[str, ...],
) -> int:
    return sum(
        any(row[f"_{field}"] is None for field in fields)
        for (_, key), group in groups.items()
        if key == platform_key
        for row in group
    )


def _wilson(successes: int, n: int) -> tuple[float, float] | None:
    if n == 0:
        return None
    proportion = successes / n
    z2 = WILSON_Z**2
    denominator = 1 + z2 / n
    center = (proportion + z2 / (2 * n)) / denominator
    margin = (
        WILSON_Z
        * math.sqrt(proportion * (1 - proportion) / n + z2 / (4 * n * n))
        / denominator
    )
    return max(0.0, center - margin), min(1.0, center + margin)


def _proportion(successes: int, n: int) -> str:
    interval = _wilson(successes, n)
    if interval is None:
        return f"{successes}/{n} (n=0; 95% Wilson CI: n/a)"
    return (
        f"{successes}/{n} ({successes / n:.1%}; 95% Wilson CI "
        f"{interval[0]:.1%}–{interval[1]:.1%})"
    )


def _money(value: Decimal | None) -> str:
    return "not recorded" if value is None else f"AED {value:.2f}"


def _number(value: float | Decimal | None, *, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _stats(values: list[Decimal]) -> tuple[Decimal | None, Decimal | None, Decimal | None]:
    if not values:
        return None, None, None
    return min(values), Decimal(str(median(values))), max(values)


def _platform_label(platform_key: str) -> str:
    rule = SERVICE_FEE_RULES.get(platform_key)
    return rule.platform if rule else platform_key


def _is_explicit_app_miss(row: dict[str, Any]) -> bool:
    notes = row.get("notes", "").casefold()
    return any(pattern in notes for pattern in NOT_FOUND_PATTERNS)


def _is_incomplete_cartly_platform(rows: list[dict[str, Any]]) -> bool:
    return any(
        INCOMPLETE_CARTLY_PLATFORM_NOTE in row.get("notes", "").casefold()
        for row in rows
    )


def _item_metrics(
    lines: list[str], rows: list[dict[str, Any]], platform_key: str
) -> None:
    platform_rows = [row for row in rows if row["platform"].casefold() == platform_key]
    outcomes = [
        row for row in platform_rows
        if row["_app_unit_price"] is not None or _is_explicit_app_miss(row)
    ]
    found = sum(row["_app_unit_price"] is not None for row in outcomes)
    excluded_match_rows = len(platform_rows) - len(outcomes)
    lines.append(
        f"- **Match rate:** {_proportion(found, len(outcomes))}; found={found}, "
        f"explicitly not found={len(outcomes) - found}; excluded rows "
        f"(blank app price without an explicit not-found note)={excluded_match_rows}."
    )

    compared = [
        row for row in platform_rows
        if row["_cartly_unit_price"] is not None and row["_app_unit_price"] is not None
    ]
    exact = sum(row["_cartly_unit_price"] == row["_app_unit_price"] for row in compared)
    within_one = sum(
        abs(row["_cartly_unit_price"] - row["_app_unit_price"]) <= Decimal("1")
        for row in compared
    )
    absolute_errors = [
        abs(row["_cartly_unit_price"] - row["_app_unit_price"])
        for row in compared
    ]
    pct_errors = [
        error / row["_app_unit_price"] * Decimal("100")
        for row, error in zip(compared, absolute_errors, strict=True)
        if row["_app_unit_price"] != 0
    ]
    median_pct = Decimal(str(median(pct_errors))) if pct_errors else None
    max_pct = max(pct_errors) if pct_errors else None
    excluded_price_rows = len(platform_rows) - len(compared)
    age_days = [
        Decimal(str((row["_validated_at"] - row["_collected_at"]).total_seconds() / 86400))
        for row in compared
        if row["_validated_at"] is not None and row["_collected_at"] is not None
    ]
    mean_age = sum(age_days, Decimal("0")) / len(age_days) if age_days else None
    excluded_age_rows = len(compared) - len(age_days)
    lines.extend(
        [
            f"- **Item price drift:** exact agreement "
            f"{_proportion(exact, len(compared))}; within AED 1 (inclusive) "
            f"{_proportion(within_one, len(compared))}; median absolute difference "
            f"{_money(Decimal(str(median(absolute_errors)))) if absolute_errors else 'n/a'}, "
            f"max {_money(max(absolute_errors)) if absolute_errors else 'n/a'} "
            f"(n={len(compared)}; excluded rows missing either unit price={excluded_price_rows}).",
            f"- **Absolute percentage difference:** median "
            f"{_number(median_pct)}%, max {_number(max_pct)}% (n={len(pct_errors)}; "
            f"excluded rows with zero app price={len(compared) - len(pct_errors)}). "
            f"Percentage denominator is the app unit price.",
            f"- **Mean data age:** {_number(mean_age, digits=2)} days (n={len(age_days)}; "
            f"excluded compared rows missing either timestamp={excluded_age_rows}).",
        ]
    )


def _basket_metric_values(
    groups: dict[tuple[str, str], list[dict[str, Any]]],
    platform_key: str,
    cartly_field: str,
    app_field: str,
) -> tuple[list[tuple[str, Decimal, Decimal]], int, int, int, int]:
    values: list[tuple[str, Decimal, Decimal]] = []
    excluded_observations = 0
    excluded_rows = 0
    incomplete_observations = 0
    incomplete_rows = 0
    for (basket_id, key), group in groups.items():
        if key != platform_key:
            continue
        if _is_incomplete_cartly_platform(group):
            excluded_observations += 1
            excluded_rows += len(group)
            incomplete_observations += 1
            incomplete_rows += len(group)
            continue
        cartly, cartly_conflict, _ = _basket_value(group, cartly_field)
        app, app_conflict, _ = _basket_value(group, app_field)
        if cartly is None or app is None or cartly_conflict or app_conflict:
            excluded_observations += 1
            excluded_rows += len(group)
            continue
        values.append((basket_id, cartly, app))
    return (
        values,
        excluded_observations,
        excluded_rows,
        incomplete_observations,
        incomplete_rows,
    )


def _error_summary(
    pairs: list[tuple[str, Decimal, Decimal]], *, money: bool
) -> tuple[int, str, str]:
    errors = [abs(left - right) for _, left, right in pairs]
    exact_count = sum(left == right for _, left, right in pairs)
    median_error = Decimal(str(median(errors))) if errors else None
    max_error = max(errors) if errors else None
    unit = _money if money else lambda value: f"{value:.2f}%"
    return (
        exact_count,
        unit(median_error) if median_error is not None else "n/a",
        unit(max_error) if max_error is not None else "n/a",
    )


def _basket_and_fee_metrics(
    lines: list[str], groups: dict[tuple[str, str], list[dict[str, Any]]], platform_key: str,
) -> None:
    label = _platform_label(platform_key)
    (
        subtotal_pairs,
        subtotal_excluded,
        subtotal_excluded_rows,
        subtotal_incomplete,
        subtotal_incomplete_rows,
    ) = _basket_metric_values(groups, platform_key, "cartly_subtotal", "app_subtotal")
    errors = [abs(cartly - app) for _, cartly, app in subtotal_pairs]
    exact = sum(cartly == app for _, cartly, app in subtotal_pairs)
    median_error = Decimal(str(median(errors))) if errors else None
    max_error = max(errors) if errors else None
    lines.append(
        f"- **Basket subtotal:** exact match {_proportion(exact, len(subtotal_pairs))}; "
        f"median absolute error {_money(median_error)}, max "
        f"{_money(max_error)} (n={len(subtotal_pairs)} basket-platform observations; "
        f"excluded observations={subtotal_excluded} "
        f"(incomplete on this platform in Cartly={subtotal_incomplete}, "
        f"other blank/conflicting values={subtotal_excluded - subtotal_incomplete}); "
        f"source item rows={subtotal_excluded_rows}, including "
        f"{subtotal_incomplete_rows} rows from incomplete platforms; "
        f"rows with either subtotal blank={_blank_source_rows(groups, platform_key, ('cartly_subtotal', 'app_subtotal'))})."
    )

    rule_pairs: list[tuple[str, Decimal, Decimal]] = []
    cartly_fee_pairs: list[tuple[str, Decimal, Decimal]] = []
    minimum_cases: list[bool] = []
    cap_cases: list[bool] = []
    unsupported = 0
    rule_excluded = 0
    cartly_excluded = 0
    rule_excluded_rows = 0
    cartly_excluded_rows = 0
    rule_incomplete = cartly_incomplete = 0
    incomplete_fee_rows = 0
    for (basket_id, key), group in groups.items():
        if key != platform_key:
            continue
        if _is_incomplete_cartly_platform(group):
            rule_excluded += 1
            cartly_excluded += 1
            rule_excluded_rows += len(group)
            cartly_excluded_rows += len(group)
            rule_incomplete += 1
            cartly_incomplete += 1
            incomplete_fee_rows += len(group)
            continue
        subtotal, subtotal_conflict, _ = _basket_value(group, "app_pre_discount_subtotal")
        actual_fee, fee_conflict, _ = _basket_value(group, "app_service_fee")
        estimate, estimate_conflict, _ = _basket_value(
            group, "cartly_service_fee_estimate"
        )
        if key not in SERVICE_FEE_RULES:
            unsupported += 1
            continue
        if subtotal is None or actual_fee is None or subtotal_conflict or fee_conflict:
            rule_excluded += 1
            rule_excluded_rows += len(group)
        else:
            calculated = Decimal(str(estimate_service_fee(label, subtotal)))
            rule_pairs.append((basket_id, calculated, actual_fee))
            fee_rule = SERVICE_FEE_RULES[key]
            unclamped = subtotal * fee_rule.rate
            minimum_cases.append(unclamped <= fee_rule.minimum)
            cap_cases.append(unclamped >= fee_rule.maximum)
        if estimate is None or actual_fee is None or estimate_conflict or fee_conflict:
            cartly_excluded += 1
            cartly_excluded_rows += len(group)
        else:
            cartly_fee_pairs.append((basket_id, estimate, actual_fee))

    rule_exact, rule_median, rule_max = _error_summary(rule_pairs, money=True)
    cartly_exact, cartly_median, cartly_max = _error_summary(
        cartly_fee_pairs, money=True
    )
    lines.append(
        f"- **Service fee rule accuracy** (recomputed from app pre-discount subtotal): "
        f"exact {_proportion(rule_exact, len(rule_pairs))}; median/max absolute error "
        f"{rule_median}/{rule_max} (n={len(rule_pairs)}; excluded observations="
        f"{rule_excluded} (incomplete on this platform in Cartly={rule_incomplete}, "
        f"other blank/conflicting values={rule_excluded - rule_incomplete}); "
        f"source item rows={rule_excluded_rows}; "
        f"pre-discount subtotal or app fee={_blank_source_rows(groups, platform_key, ('app_pre_discount_subtotal', 'app_service_fee'))}; unsupported platforms="
        f"{unsupported})."
    )
    lines.append(
        f"- **Cartly service-fee estimate error:** exact {_proportion(cartly_exact, len(cartly_fee_pairs))}; "
        f"median/max absolute error {cartly_median}/{cartly_max} "
        f"(n={len(cartly_fee_pairs)}; excluded observations={cartly_excluded} "
        f"(incomplete on this platform in Cartly={cartly_incomplete}, "
        f"other blank/conflicting values={cartly_excluded - cartly_incomplete}); "
        f"source item rows={cartly_excluded_rows}, including "
        f"{incomplete_fee_rows} rows from incomplete platforms; "
        f"or app fee={_blank_source_rows(groups, platform_key, ('cartly_service_fee_estimate', 'app_service_fee'))})."
    )
    for case_name, selected in (
        ("Minimum-clamped rule cases", [pair for pair, is_case in zip(rule_pairs, minimum_cases, strict=True) if is_case]),
        ("Maximum-capped rule cases", [pair for pair, is_case in zip(rule_pairs, cap_cases, strict=True) if is_case]),
    ):
        case_exact, case_median, case_max = _error_summary(selected, money=True)
        lines.append(
            f"  - {case_name}: exact {_proportion(case_exact, len(selected))}; "
            f"median/max absolute error {case_median}/{case_max}."
        )


def _verdict_metrics(
    lines: list[str], groups: dict[tuple[str, str], list[dict[str, Any]]]
) -> None:
    expected = ("talabat", "noon food")
    by_basket: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(dict)
    for (basket_id, platform_key), group in groups.items():
        by_basket[basket_id][platform_key] = group

    agreements = disagreements = ties = incomplete = incomplete_rows = 0
    incomplete_cartly = incomplete_cartly_rows = 0
    for platforms in by_basket.values():
        if any(key not in platforms for key in expected):
            continue
        pair_groups = [platforms[key] for key in expected]
        if any(_is_incomplete_cartly_platform(group) for group in pair_groups):
            incomplete += 1
            incomplete_rows += sum(len(group) for group in pair_groups)
            incomplete_cartly += 1
            incomplete_cartly_rows += sum(
                len(group)
                for group in pair_groups
                if _is_incomplete_cartly_platform(group)
            )
            continue
        basket_totals: dict[str, dict[str, Decimal]] = {}
        complete = True
        for platform_key, group in zip(expected, pair_groups, strict=True):
            if any(
                row["_cartly_unit_price"] is None or row["_app_unit_price"] is None
                for row in group
            ):
                complete = False
                break
            cartly, cartly_conflict, _ = _basket_value(group, "cartly_subtotal")
            app, app_conflict, _ = _basket_value(group, "app_subtotal")
            if cartly is None or app is None or cartly_conflict or app_conflict:
                complete = False
                break
            basket_totals[platform_key] = {"cartly": cartly, "app": app}
        if not complete:
            incomplete += 1
            incomplete_rows += sum(len(group) for group in pair_groups)
            continue

        def lower_side(field: str) -> int:
            talabat = basket_totals["talabat"][field]
            noon = basket_totals["noon food"][field]
            return 0 if talabat == noon else -1 if talabat < noon else 1

        cartly_verdict = lower_side("cartly")
        app_verdict = lower_side("app")
        if cartly_verdict == 0 and app_verdict == 0:
            ties += 1
        elif cartly_verdict == app_verdict:
            agreements += 1
        else:
            disagreements += 1

    decisive = agreements + disagreements
    complete_n = decisive + ties
    lines.extend(
        [
            f"- Complete on both Talabat and Noon Food: n={complete_n}; excluded "
            f"incomplete baskets={incomplete}, source item rows={incomplete_rows}; "
            f"explicitly incomplete on a Cartly platform={incomplete_cartly} "
            f"({incomplete_cartly_rows} rows).",
            f"- Agreements (same cheaper platform): {_proportion(agreements, decisive)}.",
            f"- Disagreements (including a tie on only one side): {disagreements} "
            f"(n={complete_n}; proportion {_proportion(disagreements, complete_n)}).",
            f"- Ties (both Cartly and app subtotals tie): {_proportion(ties, complete_n)}.",
        ]
    )


def _delivery_metrics(
    lines: list[str], groups: dict[tuple[str, str], list[dict[str, Any]]]
) -> None:
    by_platform: dict[str, list[tuple[str, str, str, Decimal]]] = defaultdict(list)
    excluded: dict[str, int] = defaultdict(int)
    for (basket_id, platform_key), group in groups.items():
        fee, conflict, _ = _basket_value(group, "app_delivery_fee")
        if fee is None or conflict:
            excluded[platform_key] += 1
            continue
        by_platform[platform_key].append(
            (basket_id, group[0]["restaurant"], group[0]["location"], fee)
        )

    lines.append("### Delivery fee")
    for platform_key in sorted(set(by_platform) | set(excluded)):
        observations = by_platform[platform_key]
        values = [fee for _, _, _, fee in observations]
        minimum, middle, maximum = _stats(values)
        lines.append(
            f"- **{_platform_label(platform_key)}:** n={len(values)} basket observations; "
            f"min/median/max {_money(minimum)}/{_money(middle)}/{_money(maximum)}; "
            f"excluded basket-platform observations={excluded[platform_key]}; rows "
            f"with blank delivery fee={_blank_source_rows(groups, platform_key, ('app_delivery_fee',))}."
        )

    area_platform: dict[tuple[str, str], list[tuple[str, Decimal]]] = defaultdict(list)
    for platform_key, observations in by_platform.items():
        for _, restaurant, area, fee in observations:
            area_platform[(area.casefold(), platform_key)].append((restaurant, fee))

    lines.append("")
    lines.append("Variation between restaurants at the same recorded area (descriptive only):")
    if not area_platform:
        lines.append("- Not assessable: no delivery-fee observations were recorded.")
    for (area_key, platform_key), observations in sorted(area_platform.items()):
        by_restaurant: dict[str, list[Decimal]] = defaultdict(list)
        display_area = area_key
        for restaurant, fee in observations:
            by_restaurant[restaurant].append(fee)
        if len(by_restaurant) < 2:
            variation = "not assessable (fewer than two restaurants)"
        else:
            restaurant_medians = {
                Decimal(str(median(fees))) for fees in by_restaurant.values()
            }
            variation = "yes" if len(restaurant_medians) > 1 else "no"
        lines.append(
            f"- **{_platform_label(platform_key)} / {display_area}:** {variation}; "
            f"delivery-fee observations n={len(observations)}; "
            f"restaurants={len(by_restaurant)}."
        )


def _cash_fee_metrics(
    lines: list[str], groups: dict[tuple[str, str], list[dict[str, Any]]]
) -> None:
    observations: dict[tuple[str, str], list[tuple[str, str, Decimal]]] = defaultdict(list)
    excluded = 0
    for (basket_id, platform_key), group in groups.items():
        fee, conflict, _ = _basket_value(group, "cash_handling_fee_shown")
        if fee is None or conflict:
            excluded += 1
            continue
        payment_methods = {row["payment_method"] or "(not recorded)" for row in group}
        if len(payment_methods) > 1:
            lines.append(
                f"- Data note: basket {basket_id} has conflicting payment methods; "
                "cash-fee observation not grouped."
            )
            excluded += 1
            continue
        payment = next(iter(payment_methods))
        observations[(platform_key, payment)].append(
            (basket_id, group[0]["restaurant"], fee)
        )
    lines.append("### Cash handling fee")
    if not observations:
        lines.append("- No fee observations were recorded.")
    for (platform_key, payment), entries in sorted(observations.items()):
        details = "; ".join(
            f"{basket_id} / {restaurant}: {_money(fee)}"
            for basket_id, restaurant, fee in entries
        )
        lines.append(
            f"- **{_platform_label(platform_key)} / {payment}:** n={len(entries)}; "
            f"{details}."
        )
    blank_rows = sum(
        row["_cash_handling_fee_shown"] is None
        for group in groups.values()
        for row in group
    )
    lines.append(
        f"- Excluded basket-platform observations with blank/conflicting fee: {excluded}; "
        f"source rows with blank fee={blank_rows}."
    )


def _location_counts(rows: list[dict[str, Any]]) -> tuple[set[str], set[str]]:
    cities: set[str] = set()
    areas: set[str] = set()
    for row in rows:
        parts = [part.strip() for part in row.get("location", "").split("/")]
        if len(parts) >= 3:
            cities.add(parts[-2].casefold())
            areas.add(parts[-1].casefold())
        elif row.get("location"):
            areas.add(row["location"].casefold())
    return cities, areas


def analyze_rows(rows: list[dict[str, Any]], source_name: str) -> str:
    groups = _platform_groups(rows)
    platforms = sorted({row["platform"].casefold() for row in rows})
    restaurants = {row["restaurant"].casefold() for row in rows}
    basket_ids = {row["basket_id"] for row in rows}
    cities, areas = _location_counts(rows)
    all_age_days = [
        (row["_validated_at"] - row["_collected_at"]).total_seconds() / 86400
        for row in rows
        if row["_validated_at"] is not None and row["_collected_at"] is not None
    ]
    mean_age = sum(all_age_days) / len(all_age_days) if all_age_days else None

    lines = [
        "# Validation Results Summary",
        "",
        f"Source: `{Path(source_name).name}`; item-platform rows={len(rows)}, "
        f"baskets={len(basket_ids)}, restaurants={len(restaurants)}.",
        "",
        "## Layout and assumptions",
        "",
        "- The template and exporter use one row per requested item per platform. "
        "`cartly_unit_price` and `app_unit_price` are item-row values; quantity is "
        "recorded alongside them.",
        "- The exporter repeats `cartly_subtotal` and `cartly_service_fee_estimate` "
        "on every row for a basket-platform. This analyzer treats those and all "
        "app-observed basket totals/fees (`app_subtotal`, `app_pre_discount_subtotal`, "
        "`app_service_fee`, `app_delivery_fee`, `app_discount`, `app_tax`, "
        "`cash_handling_fee_shown`, and `app_total`) as basket-platform values, "
        "not per-item amounts. Repeated values are counted once. Conflicting "
        "nonblank repetitions exclude that basket-platform observation for the "
        "affected metric.",
        "- Blank app-observation cells mean not recorded and are excluded, not "
        "interpreted as zero or as a failed match. Because the template has no "
        "match-status column, a missing app item is counted as an explicit miss "
        "only when `notes` contains a clear phrase such as “not found in app”; "
        "otherwise that blank is excluded from match-rate n.",
        "- Unit price percentage difference uses the app price as denominator. "
        "A zero app price is excluded from percentage statistics but remains in "
        "the AED-difference and agreement metrics. Exact agreement means equal "
        "recorded numeric values; within AED 1 is inclusive.",
        "- For basket-verdict completeness, every requested item on both Talabat "
        "and Noon Food must have both unit prices recorded and consistent basket "
        "subtotals. A tie is a verdict; a tie on only one side counts as a "
        "disagreement.",
        "- Naive timestamps are interpreted as UAE local time (UTC+04:00); "
        "timestamps with offsets are converted to UTC.",
        "",
        "## Item and basket results",
        "",
    ]
    if not rows:
        lines.append("No validation rows were present.")
    for platform_key in platforms:
        lines.extend([f"### {_platform_label(platform_key)}", ""])
        _item_metrics(lines, rows, platform_key)
        _basket_and_fee_metrics(lines, groups, platform_key)
        lines.append("")

    _verdict_metrics(lines, groups)
    lines.extend(["", "## Delivery fee", ""])
    _delivery_metrics(lines, groups)
    lines.extend(["", "## Cash handling fee", ""])
    _cash_fee_metrics(lines, groups)
    lines.extend(["", "## Caveats", ""])
    lines.append(
        f"- This is a small sample: {len(basket_ids)} baskets across "
        f"{len(restaurants)} restaurants, {len(cities)} recorded cities, and "
        f"{len(areas)} recorded areas."
    )
    lines.append(
        f"- Mean recorded data age is {_number(mean_age, digits=2)} days "
        f"(n={len(all_age_days)} rows with both timestamps); ages are "
        "validated_at minus collected_at."
    )
    lines.append(
        "- The protocol calls for one city and one area, same-address comparisons, "
        "prepaid/card first, and no promo codes. These conditions are not all "
        "independently verifiable from the CSV; discounts or exceptions should be "
        "documented in notes."
    )
    lines.append(
        "- Results are specific to the recorded observations and are not "
        "generalisable. Service-fee rules are the configured, unverified rules; "
        "delivery fees are descriptive only. No accuracy claim is made beyond "
        "these data."
    )
    lines.append("")
    return "\n".join(lines)


def run_analysis(input_path: Path, output_path: Path) -> str:
    rows = read_validation_csv(input_path)
    summary = analyze_rows(rows, input_path.name)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(summary, encoding="utf-8", newline="\n")
    print(summary)
    return summary


def main() -> int:
    args = parse_args()
    try:
        run_analysis(args.filled_csv, args.output)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"validation analysis failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
