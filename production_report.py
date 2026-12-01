"""Read-only production database analysis and Markdown report generation."""

from __future__ import annotations

import hashlib
import sqlite3
import tempfile
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from typing import Any

import database


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _cell(value: Any) -> str:
    if value is None or value == "":
        return "Unavailable"
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _number(value: Any, digits: int = 2) -> str:
    return "Unavailable" if value is None else f"{float(value):,.{digits}f}"


def _percent(value: Any) -> str:
    return "Unavailable" if value is None else f"{float(value):.2f}%"


def _table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    if rows:
        lines.extend("| " + " | ".join(_cell(value) for value in row) + " |" for row in rows)
    else:
        lines.append("| " + " | ".join(["Unavailable"] + [""] * (len(headers) - 1)) + " |")
    return lines


def generate_production_validation_report(
    *, database_path: str | Path, report_path: str | Path,
) -> dict[str, Any]:
    """Analyze a consistent read-only SQLite snapshot and write a Markdown report."""
    source_path = Path(database_path).expanduser().resolve()
    output_path = Path(report_path).expanduser().resolve()
    if not source_path.is_file():
        raise FileNotFoundError(f"Production database does not exist: {source_path}")
    if source_path.stat().st_size == 0:
        raise ValueError(f"Production database is empty: {source_path}")

    source_hash_before = _sha256(source_path)
    original_database_path = database.DB_NAME
    with tempfile.TemporaryDirectory(prefix="cartly-production-report-") as temp_dir:
        snapshot_path = Path(temp_dir) / "production_snapshot.sqlite"
        source = sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True)
        try:
            integrity = source.execute("PRAGMA quick_check").fetchone()[0]
            if integrity != "ok":
                raise ValueError(f"Production database integrity check failed: {integrity}")
            snapshot = sqlite3.connect(snapshot_path)
            try:
                source.backup(snapshot)
            finally:
                snapshot.close()
        finally:
            source.close()

        database.DB_NAME = str(snapshot_path)
        try:
            database.create_database()
            result = _analyze_snapshot(source_path, source_hash_before)
        finally:
            database.DB_NAME = original_database_path

    source_hash_after = _sha256(source_path)
    if source_hash_before != source_hash_after:
        raise RuntimeError("Production database changed during read-only report generation")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(result["markdown"], encoding="utf-8")
    return {
        "source_database": str(source_path),
        "report_path": str(output_path),
        "source_sha256": source_hash_after,
        "production_database_unchanged": True,
        "summary": result["summary"],
    }


def _analyze_snapshot(source_path: Path, source_hash: str) -> dict[str, Any]:
    conn = sqlite3.connect(database.DB_NAME)
    conn.row_factory = sqlite3.Row
    try:
        required = {
            "restaurant_snapshots", "menu_items", "item_mappings", "canonical_items",
            "collection_runs", "fee_observations",
        }
        tables = {
            row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        missing = required - tables
        if missing:
            raise ValueError("Production database is missing tables: " + ", ".join(sorted(missing)))

        snapshots = conn.execute(
            "SELECT * FROM restaurant_snapshots ORDER BY collected_at, id"
        ).fetchall()
        now = datetime.now(timezone.utc)
        parsed_times = [
            parsed for row in snapshots
            if (parsed := database._parse_snapshot_time(row["collected_at"])) is not None
        ]
        analysis_days = max(1, (now - min(parsed_times)).days + 1) if parsed_times else 30

        def scope_key(restaurant: Any, country: Any, city: Any, location: Any) -> tuple[str, str, str, str]:
            return (
                database._canonical_restaurant(str(restaurant or "")).casefold(),
                str(country or "").strip().casefold(),
                str(city or "").strip().casefold(),
                str(location or "").strip().casefold(),
            )

        scopes: dict[tuple[str, str, str, str], dict[str, Any]] = {}
        latest_snapshots: dict[tuple[str, str, str, str, str], sqlite3.Row] = {}
        platforms = set()
        restaurants = set()
        locations = set()
        for row in snapshots:
            key = scope_key(row["restaurant"], row["country"], row["city"], row["location"])
            scope = scopes.setdefault(key, {
                "restaurant": row["restaurant"], "country": row["country"], "city": row["city"],
                "location": row["location"], "platforms": set(), "expected_platforms": set(),
            })
            scope["platforms"].add(str(row["platform"]))
            platforms.add(str(row["platform"]))
            restaurants.add(key[:3])
            if row["location"] and str(row["location"]).strip():
                locations.add(str(row["location"]))
            snapshot_key = (*key, str(row["platform"] or "").casefold())
            previous = latest_snapshots.get(snapshot_key)
            row_time = database._parse_snapshot_time(row["collected_at"])
            previous_time = database._parse_snapshot_time(previous["collected_at"]) if previous else None
            if previous is None or (row_time is not None and (previous_time is None or row_time > previous_time)):
                latest_snapshots[snapshot_key] = row

        collection = database.get_collection_health_report()
        for configured in collection["configured_platform_coverage"]:
            key = scope_key(configured.get("restaurant"), configured.get("country"), configured.get("city"), configured.get("location"))
            scope = scopes.setdefault(key, {
                "restaurant": configured.get("restaurant"), "country": configured.get("country"),
                "city": configured.get("city"), "location": configured.get("location"),
                "platforms": set(), "expected_platforms": set(),
            })
            scope["expected_platforms"].update(configured["expected_platforms"])

        latest_rows = []
        freshness_counts = {"fresh": 0, "recent": 0, "aging": 0, "stale": 0, "unavailable": 0}
        for row in latest_snapshots.values():
            freshness = database.get_snapshot_freshness(row["collected_at"])
            band = freshness["freshness_status"]
            if band not in freshness_counts:
                band = "unavailable"
            freshness_counts[band] += 1
            latest_rows.append((row, band, freshness["age_minutes"]))
        latest_rows.sort(key=lambda entry: (
            str(entry[0]["restaurant"] or "").casefold(),
            str(entry[0]["location"] or "").casefold(),
            str(entry[0]["platform"] or "").casefold(),
        ))

        mappings = conn.execute(
            """
            SELECT m.platform, m.platform_item_name, m.normalized_name, m.match_method,
                   m.status, m.canonical_item_id, c.restaurant, c.normalized_name AS canonical_normalized
            FROM item_mappings m JOIN canonical_items c ON c.id = m.canonical_item_id
            """
        ).fetchall()
        confirmed_mappings = sum(str(row["status"]).casefold() == "confirmed" for row in mappings)
        exact_confirmed = [
            row for row in mappings
            if str(row["status"]).casefold() == "confirmed"
            and str(row["match_method"]).casefold() == "exact_normalized"
            and row["normalized_name"] == row["canonical_normalized"]
            and database.normalize_item_name(row["platform_item_name"]) == row["normalized_name"]
        ]
        exact_platform_item_mappings = {
            (
                database._canonical_restaurant(str(row["restaurant"] or "")).casefold(),
                row["canonical_item_id"], str(row["platform"]).casefold(),
            )
            for row in exact_confirmed
        }
        mappings_by_restaurant_platform: dict[tuple[str, str], set[int]] = {}
        mappings_by_canonical: dict[tuple[str, int], set[str]] = {}
        for restaurant_key, canonical_id, platform_key in exact_platform_item_mappings:
            mappings_by_restaurant_platform.setdefault((restaurant_key, platform_key), set()).add(canonical_id)
            mappings_by_canonical.setdefault((restaurant_key, canonical_id), set()).add(platform_key)
        shared_canonical_count = sum(len(platform_set) >= 2 for platform_set in mappings_by_canonical.values())

        insufficient: list[dict[str, Any]] = []
        valid_comparisons: list[dict[str, Any]] = []
        coverage_rows = []
        for key, scope in sorted(scopes.items()):
            observed_platforms = sorted(scope["platforms"], key=str.casefold)
            expected_platforms = sorted(scope["expected_platforms"], key=str.casefold)
            represented_keys = {value.casefold() for value in observed_platforms}
            comparison_possible = len(observed_platforms) >= 2
            if comparison_possible:
                comparison_status = "comparison possible"
            else:
                comparison_status = "insufficient comparison data"
            coverage_rows.append({
                **scope,
                "represented_platforms": observed_platforms,
                "has_talabat": "talabat" in represented_keys,
                "has_noon_food": "noon food" in represented_keys,
                "two_platform_comparison_possible": comparison_possible,
                "comparison_status": comparison_status,
                "missing_configured_platforms": [
                    value for value in expected_platforms if value.casefold() not in represented_keys
                ],
            })

            platform_pairs = list(combinations(observed_platforms, 2))
            if not platform_pairs:
                expected_pair = next(iter(combinations(expected_platforms, 2)), None)
                platform_a = observed_platforms[0] if observed_platforms else (expected_pair[0] if expected_pair else "Unavailable")
                platform_b = next((value for value in expected_platforms if value.casefold() != platform_a.casefold()), "Unavailable")
                insufficient.append({
                    **scope, "platform_a": platform_a, "platform_b": platform_b,
                    "shared_confirmed_exact_mappings": 0,
                    "reason": "Only one or no platforms have persisted snapshots for this configured/observed restaurant-location scope.",
                })
                continue

            for platform_a, platform_b in platform_pairs:
                common_mapping_ids = (
                    mappings_by_restaurant_platform.get((key[0], platform_a.casefold()), set())
                    & mappings_by_restaurant_platform.get((key[0], platform_b.casefold()), set())
                )
                comparison = database.get_price_gap_analysis(
                    restaurant=scope["restaurant"], country=scope["country"], city=scope["city"],
                    location=scope["location"] or "", platform_a=platform_a, platform_b=platform_b,
                    days=analysis_days, item_limit=500,
                )
                context = {**scope, "platform_a": platform_a, "platform_b": platform_b}
                if comparison["status"] == "ok":
                    valid_comparisons.append({**context, **comparison})
                else:
                    reason = (
                        "No shared confirmed exact_normalized mappings."
                        if not common_mapping_ids
                        else "Shared mappings exist, but no valid positive available prices were paired within the historical window."
                    )
                    insufficient.append({
                        **context, "shared_confirmed_exact_mappings": len(common_mapping_ids),
                        "reason": reason,
                    })

        overall = database.get_overall_health_report()
        quality = overall["data_quality"]
        collection_runs = conn.execute("SELECT * FROM collection_runs ORDER BY started_at, id").fetchall()
        menu_row_count = conn.execute("SELECT COUNT(*) FROM menu_items").fetchone()[0]
        distinct_item_count = sum(database._distinct_menu_item_counts(conn).values())
        summary = {
            "snapshots": len(snapshots),
            "menu_rows": menu_row_count,
            "distinct_items": distinct_item_count,
            "restaurants_with_data": len(restaurants),
            "restaurant_location_scopes": len(scopes),
            "platforms_represented": len(platforms),
            "locations_represented": len(locations),
            "latest_snapshot_targets": len(latest_rows),
            "valid_price_gap_comparisons": len(valid_comparisons),
            "comparable_item_observations": sum(item["summary"]["comparable_item_count"] for item in valid_comparisons),
            "insufficient_comparisons": len(insufficient),
            "confirmed_mappings": confirmed_mappings,
            "confirmed_exact_platform_item_mappings": len(exact_platform_item_mappings),
            "shared_exact_confirmed_canonical_items": shared_canonical_count,
            "collection_runs": len(collection_runs),
            "data_quality_errors": quality["errors"],
            "data_quality_warnings": quality["warnings"],
            "overall_health": overall["status"],
        }

        lines = [
            "# Cartly Production Validation Report", "",
            f"- Generated (UTC): {now.isoformat()}",
            f"- Source database: `{source_path}`",
            f"- Source SHA-256: `{source_hash}`",
            "- Source integrity: `ok` (read-only connection plus temporary SQLite backup snapshot).",
            "- Production database writes: `none`; source checksum was verified unchanged after analysis.",
            f"- Historical window: {analysis_days} days, starting at the oldest parseable persisted snapshot.",
            "", "## A. Executive Summary", "",
            f"- Restaurant-market records with snapshots: **{len(restaurants)}**; restaurant-location scopes including configured scopes: **{len(scopes)}**.",
            f"- Valid two-platform price-gap comparisons: **{len(valid_comparisons)}**; comparable item observations: **{summary['comparable_item_observations']}**.",
            f"- Scopes/pairs with insufficient comparison data: **{len(insufficient)}**.",
            f"- Collection health: **{collection['status']}**; overall health: **{overall['status']}**.",
            f"- Data-quality findings: **{quality['errors']} errors**, **{quality['warnings']} warnings**, **{quality['informational_findings']} informational**.",
            "- These are internal persisted-data findings only. No live platform accuracy or checkout accuracy is claimed.",
            "", "## B. Dataset Coverage", "",
            f"- Snapshots: **{len(snapshots)}**; menu rows: **{menu_row_count}**; distinct items: **{distinct_item_count}** (across snapshots); fee observations: **{conn.execute('SELECT COUNT(*) FROM fee_observations').fetchone()[0]}**.",
            f"- Restaurants: **{len(restaurants)}**; platforms: **{len(platforms)}** ({', '.join(sorted(platforms)) or 'Unavailable'}); non-empty locations: **{len(locations)}**.",
            f"- Latest snapshot freshness bands: fresh **{freshness_counts['fresh']}**, recent **{freshness_counts['recent']}**, aging **{freshness_counts['aging']}**, stale **{freshness_counts['stale']}**, unavailable **{freshness_counts['unavailable']}**.",
            "", "### Restaurant/Location Platform Coverage", "",
        ]
        lines.extend(_table(
            ["Restaurant", "Country", "City", "Location", "Platforms represented", "Talabat data", "Noon Food data", "Two-platform comparison", "Configured platforms missing"],
            [[
                row["restaurant"], row["country"], row["city"], row["location"] or "(missing)",
                ", ".join(row["represented_platforms"]) or "None",
                "Yes" if row["has_talabat"] else "No",
                "Yes" if row["has_noon_food"] else "No",
                row["comparison_status"], ", ".join(row["missing_configured_platforms"]) or "None",
            ] for row in coverage_rows],
        ))
        lines.extend(["", "### Latest Snapshot per Restaurant/Platform/Location", ""])
        lines.extend(_table(
            ["Restaurant", "Country", "City", "Location", "Platform", "Snapshot ID", "Collected at", "Freshness", "Age minutes"],
            [[
                row["restaurant"], row["country"], row["city"], row["location"] or "(missing)",
                row["platform"], row["id"], row["collected_at"], band, age,
            ] for row, band, age in latest_rows],
        ))

        lines.extend(["", "## C. Price-Gap Findings", ""])
        lines.extend(_table(
            ["Restaurant", "Country", "City", "Location", "Platform A", "Platform B", "Items", "Median abs gap", "Median gap %", "P90 abs gap", "P90 gap %", ">5% different", ">10% different", "A cheaper", "B cheaper", "Equal", "Winner", "Latest delivery/service fee gap A-B"],
            [[
                item["restaurant"], item["country"], item["city"], item["location"] or "(missing)",
                item["platform_a"], item["platform_b"], item["summary"]["comparable_item_count"],
                _number(item["summary"]["median_absolute_price_gap"]),
                _percent(item["summary"]["median_percentage_price_gap"]),
                _number(item["summary"]["p90_absolute_price_gap"]),
                _percent(item["summary"]["p90_percentage_price_gap"]),
                _percent(item["summary"]["percentage_over_5_percent_more_expensive"]),
                _percent(item["summary"]["percentage_over_10_percent_more_expensive"]),
                item["summary"]["platform_a_cheaper_count"], item["summary"]["platform_b_cheaper_count"],
                item["summary"]["equal_price_count"],
                item["summary"]["platform_winner"] or f"Not claimed ({item['summary']['winner_status']})",
                "Unavailable" if not item["fee_comparison"] or not item["fee_comparison"]["latest"] else
                f"{_number(item['fee_comparison']['latest']['delivery_fee_difference_a_minus_b'])} / {_number(item['fee_comparison']['latest']['service_fee_difference_a_minus_b'])}",
            ] for item in valid_comparisons],
        ))
        lines.extend(["", f"- Confirmed mappings: **{confirmed_mappings}**; valid confirmed exact_normalized platform-item mappings: **{len(exact_platform_item_mappings)}**; shared canonical items across platforms: **{shared_canonical_count}**.", ""])
        lines.extend(_table(
            ["Restaurant", "Location", "Platform A", "Platform B", "Paired transitions", "Cheapest-platform changes", "Change rate"],
            [[
                item["restaurant"], item["location"] or "(missing)", item["platform_a"], item["platform_b"],
                item["historical_cheapest_changes"]["observation_transitions"],
                item["historical_cheapest_changes"]["changes"],
                _percent(100 * item["historical_cheapest_changes"]["change_rate"]
                         if item["historical_cheapest_changes"]["change_rate"] is not None else None),
            ] for item in valid_comparisons],
        ))

        lines.extend(["", "## D. Collection Health", ""])
        lines.extend([
            f"- Runs: **{collection['total_runs']} total**, **{collection['successful_runs']} successful**, **{collection['failed_runs']} failed**, **{collection['partial_runs']} partial**.",
            f"- Success rate: **{_percent(100 * collection['success_rate'] if collection['success_rate'] is not None else None)}**; failure rate: **{_percent(100 * collection['failure_rate'] if collection['failure_rate'] is not None else None)}**.",
            f"- Latest successful collection: **{_cell(collection['latest_successful_collection'])}** (source: {_cell(collection.get('latest_successful_collection_source'))}); latest failed: **{_cell(collection['latest_failed_collection'])}**.",
            f"- Average recorded duration: **{_number(collection['average_duration_seconds'])} seconds**; snapshots produced: **{collection['snapshots_produced']}**; items reported produced: **{_cell(collection['items_produced'])}**.",
            f"- Stale targets: **{collection['stale_restaurant_count']}**; stale snapshots: **{collection['stale_snapshot_count']}**; significant item-count drops: **{len(collection['item_count_drops'])}**.",
            "", "### Per-Platform Collection Health", "",
        ])
        lines.extend(_table(
            ["Platform", "Runs", "Success", "Failed", "Partial", "Success rate", "Failure rate", "Health"],
            [[
                row["platform"], row["total_runs"], row["successful_runs"], row["failed_runs"], row["partial_runs"],
                _percent(100 * row["success_rate"] if row["success_rate"] is not None else None),
                _percent(100 * row["failure_rate"] if row["failure_rate"] is not None else None), row["health_status"],
            ] for row in collection["per_platform"]],
        ))
        lines.extend(["", "### Per-Target Collection Status", ""])
        lines.extend(_table(
            ["Restaurant", "Platform", "Location", "Configuration", "Target status", "Freshness", "Latest snapshot", "Reason"],
            [[
                row.get("restaurant"), row.get("platform"), row.get("location") or "(missing)",
                row.get("configuration_status"), row.get("target_status"), row.get("freshness_status"),
                row.get("latest_snapshot_id"), row.get("target_status_reason"),
            ] for row in collection["per_target"]],
        ))
        lines.extend(["", "### Configured Platform Coverage", ""])
        lines.extend(_table(
            ["Restaurant", "Country", "City", "Location", "Expected", "Recent success", "Missing", "Status"],
            [[
                row.get("restaurant"), row.get("country"), row.get("city"), row.get("location") or "(missing)",
                ", ".join(row["expected_platforms"]), ", ".join(row["recent_successful_platforms"]),
                ", ".join(row["missing_platforms"]) or "None", row["status"],
            ] for row in collection["configured_platform_coverage"]],
        ))
        lines.extend(["", "### Stale Targets and Significant Item-Count Drops", ""])
        stale_findings = [
            ["Stale target", row["restaurant"], row["platform"], row["location"] or "(missing)", row["latest_successful_collection"]]
            for row in collection["stale_restaurants"]
        ] + [
            ["Stale snapshot", row.get("restaurant"), row.get("platform"), row.get("location"), row.get("collected_at")]
            for row in collection["stale_snapshots"]
        ] + [
            ["Item-count drop", row.get("restaurant"), row.get("platform"), row.get("location"),
             f"{row.get('item_count')} vs recent median {row.get('recent_median_item_count')}"]
            for row in collection["item_count_drops"]
        ]
        lines.extend(_table(["Finding", "Restaurant", "Platform", "Location", "Details"], stale_findings))

        lines.extend(["", "## E. Data-Quality Findings", ""])
        lines.extend([
            f"- Overall health: **{overall['status']}**; total checks: **{overall['total_checks']} rule groups**.",
            f"- Data-quality checks: **{quality['total_checks']}**; errors: **{quality['errors']}**, warnings: **{quality['warnings']}**, informational: **{quality['informational_findings']}**.",
            f"- Affected restaurants: **{len(quality['affected_restaurants'])}**; platforms: **{len(quality['affected_platforms'])}**; locations: **{len(quality['affected_locations'])}**; snapshots: **{len(quality['affected_snapshots'])}**.",
            "", "### Issue Breakdown", "",
        ])
        lines.extend(_table(
            ["Issue type", "Count"],
            [[name, count] for name, count in sorted(quality["issue_breakdown_by_type"].items())],
        ))
        lines.extend(["", "### Duplicate Normalized-Name Classifications", ""])
        lines.extend(_table(
            ["Classification", "Duplicate extra records"],
            [[name, count] for name, count in sorted(quality["duplicate_classification_counts"].items())],
        ))
        lines.extend(["", "### Findings (first 100)", ""])
        lines.extend(_table(
            ["Severity", "Issue", "Reason/classification", "Restaurant", "Platform", "Location", "Snapshot", "Source value", "Message"],
            [[
                row["severity"], row["issue_type"],
                row.get("reason") or row.get("price_issue_reason") or row.get("classification") or "Unavailable",
                row.get("restaurant"), row.get("platform"), row.get("location") or "(missing)",
                row.get("snapshot_id"), row.get("source_value", row.get("value")), row["message"],
            ] for row in quality["issues"][:100]],
        ))
        if len(quality["issues"]) > 100:
            lines.append(f"\nFirst 100 of {len(quality['issues'])} findings shown; counts include all findings.")

        lines.extend(["", "## F. Insufficient Comparison Data", ""])
        lines.extend(_table(
            ["Restaurant", "Country", "City", "Location", "Platform A", "Platform B", "Shared exact mappings", "Reason"],
            [[
                row["restaurant"], row["country"], row["city"], row["location"] or "(missing)",
                row["platform_a"], row["platform_b"], row["shared_confirmed_exact_mappings"], row["reason"],
            ] for row in insufficient],
        ))
        lines.extend([
            "", "## G. Important Limitations", "",
            "- The report uses persisted internal observations; live platform correctness was not independently verified.",
            "- No checkout validation is present; checkout accuracy is not claimed.",
            "- Price gaps use only confirmed exact_normalized mappings, valid positive prices, available menu rows, and matching restaurant/country/city/location/platform boundaries.",
            "- Snapshot comparisons use a maximum 24-hour time difference; absent fee observations and unmatched data remain unavailable.",
            "- Winners require at least three comparable items and a strict majority; otherwise no winner is claimed.",
            "- Repeated or configured-but-unobserved data must be distinguished from a measured zero.",
            "", "## H. Recommended Next Actions", "",
            "1. Review high-severity data-quality findings and address collection/parser causes without rewriting historical records.",
            "2. Refresh stale configured restaurant/platform/location targets and investigate missing platform coverage.",
            "3. Increase reviewed exact-confirmed mapping coverage where comparisons are insufficient.",
            "4. Collect paired fee observations where fee deltas are required.",
            "5. Perform explicit checkout validation before making any checkout-accuracy claim.", "",
        ])

        return {"summary": summary, "markdown": "\n".join(lines)}
    finally:
        conn.close()
