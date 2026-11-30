"""Read-only menu parity and price-volatility measurements."""

from __future__ import annotations

import argparse
import csv
import json
import math
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, pstdev
from typing import Any, Iterable

import database


MIN_VOLATILITY_SNAPSHOTS = 5
MIN_VOLATILITY_SPAN_DAYS = 3


def calculate_menu_parity(
    talabat_items: Iterable[str], noon_items: Iterable[str],
) -> dict[str, int | float]:
    talabat = {database._normalize_name(name) for name in talabat_items}
    noon = {database._normalize_name(name) for name in noon_items}
    talabat.discard("")
    noon.discard("")
    matched = talabat & noon
    union = talabat | noon
    return {
        "matched_count": len(matched),
        "union_count": len(union),
        "parity_rate": len(matched) / len(union) if union else 0.0,
        "talabat_only_count": len(talabat - noon),
        "noon_only_count": len(noon - talabat),
    }


def calculate_price_volatility(
    observations: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    ordered = sorted(
        (
            (_parse_datetime(row["collected_at"]), float(row["price"]))
            for row in observations
            if row.get("collected_at") is not None
            and _is_positive_finite(row.get("price"))
        ),
        key=lambda item: item[0],
    )
    count = len(ordered)
    span_days = (
        (ordered[-1][0] - ordered[0][0]).total_seconds() / 86400
        if count > 1
        else 0.0
    )
    result: dict[str, Any] = {
        "status": "sufficient",
        "snapshot_count": count,
        "span_days": span_days,
        "coefficient_of_variation": None,
        "minimum_price": None,
        "maximum_price": None,
        "minimum_change": None,
        "maximum_change": None,
    }
    if count < MIN_VOLATILITY_SNAPSHOTS or span_days < MIN_VOLATILITY_SPAN_DAYS:
        result["status"] = "insufficient_history"
        return result

    prices = [price for _, price in ordered]
    average = mean(prices)
    result["coefficient_of_variation"] = pstdev(prices) / average if average else None
    result["minimum_price"] = min(prices)
    result["maximum_price"] = max(prices)
    changes = [
        {
            "from_collected_at": previous_time.isoformat(),
            "to_collected_at": current_time.isoformat(),
            "from_price": previous_price,
            "to_price": current_price,
            "amount": current_price - previous_price,
            "percentage": ((current_price - previous_price) / previous_price) * 100,
        }
        for (previous_time, previous_price), (current_time, current_price)
        in zip(ordered, ordered[1:])
    ]
    result["minimum_change"] = min(changes, key=lambda change: change["amount"])
    result["maximum_change"] = max(changes, key=lambda change: change["amount"])
    return result


def _is_positive_finite(value: Any) -> bool:
    if value is None:
        return False
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(numeric) and numeric > 0


def _parse_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed
    return parsed.astimezone(timezone.utc).replace(tzinfo=None)


def _readonly_connection(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise FileNotFoundError(f"database does not exist: {path}")
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _eligible_names(
    conn: sqlite3.Connection, snapshot_id: int | None,
) -> list[str]:
    if snapshot_id is None:
        return []
    return [
        item_name
        for item_name, (_display_name, _price) in database._basket_menu_items(
            conn, snapshot_id
        ).items()
    ]


def _latest_successful_snapshot_ids(
    conn: sqlite3.Connection, *, include_legacy: bool = False,
) -> dict[tuple[str, str, str, str], dict[str, int]]:
    legacy_query = """
        UNION ALL
        SELECT s.id, s.restaurant, s.country, s.city,
               COALESCE(s.location, '') AS location, s.platform,
               s.collected_at AS snapshot_order
        FROM restaurant_snapshots s
        WHERE NOT EXISTS (
            SELECT 1 FROM collection_runs r WHERE r.snapshot_id = s.id
        )
    """ if include_legacy else ""
    run_order = (
        "COALESCE(r.completed_at, r.started_at, s.collected_at)"
        if include_legacy
        else "COALESCE(r.completed_at, r.started_at)"
    )
    rows = conn.execute(
        f"""
        SELECT snapshot_id, restaurant, country, city, location, platform
        FROM (
            SELECT s.id AS snapshot_id, s.restaurant, s.country, s.city,
                   COALESCE(s.location, '') AS location, s.platform,
                   {run_order} AS snapshot_order
            FROM collection_runs r
            JOIN restaurant_snapshots s ON s.id = r.snapshot_id
            WHERE LOWER(r.status) = 'success'
            {legacy_query}
        )
        ORDER BY snapshot_order DESC, snapshot_id DESC
        """
    ).fetchall()
    result: dict[tuple[str, str, str, str], dict[str, int]] = {}
    for snapshot_id, restaurant, country, city, location, platform in rows:
        key = (restaurant, country, city, location)
        platform_snapshots = result.setdefault(key, {})
        platform_snapshots.setdefault(platform, snapshot_id)
    return result


def get_menu_parity(
    *,
    restaurant: str,
    country: str,
    city: str,
    location: str,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    db_path = Path(database_path or database.DB_NAME)
    conn = _readonly_connection(db_path)
    try:
        snapshots = _latest_successful_snapshot_ids(conn).get(
            (restaurant, country, city, location), {}
        )
        talabat_items = _eligible_names(conn, snapshots.get("Talabat"))
        noon_items = _eligible_names(conn, snapshots.get("Noon Food"))
        counts = calculate_menu_parity(talabat_items, noon_items)
        return {
            "restaurant": restaurant,
            "country": country,
            "city": city,
            "location": location,
            **counts,
        }
    finally:
        conn.close()


def _export_parity(
    conn: sqlite3.Connection, *, include_legacy: bool = False,
) -> list[dict[str, Any]]:
    rows = []
    for (restaurant, country, city, location), snapshots in sorted(
        _latest_successful_snapshot_ids(
            conn, include_legacy=include_legacy
        ).items()
    ):
        talabat_items = _eligible_names(conn, snapshots.get("Talabat"))
        noon_items = _eligible_names(conn, snapshots.get("Noon Food"))
        if not snapshots.get("Talabat") and not snapshots.get("Noon Food"):
            continue
        rows.append(
            {
                "restaurant": restaurant,
                "country": country,
                "city": city,
                "location": location,
                **calculate_menu_parity(talabat_items, noon_items),
            }
        )
    return rows


def _export_volatility(
    conn: sqlite3.Connection, *, include_legacy: bool = False,
) -> list[dict[str, Any]]:
    if include_legacy:
        run_filter = "(LOWER(r.status) = 'success' OR r.snapshot_id IS NULL)"
        run_join = "LEFT JOIN collection_runs r ON s.id = r.snapshot_id"
    else:
        run_filter = "LOWER(r.status) = 'success'"
        run_join = "JOIN collection_runs r ON s.id = r.snapshot_id"
    rows = conn.execute(
        f"""
        SELECT s.id, s.restaurant, s.country, s.city, COALESCE(s.location, '') AS location,
               s.platform, m.item_name, m.price_aed, s.collected_at
        FROM restaurant_snapshots s
        {run_join}
        JOIN menu_items m ON m.snapshot_id = s.id
        WHERE {run_filter}
          AND typeof(m.price_aed) IN ('integer', 'real')
          AND m.price_aed > 0
        ORDER BY s.restaurant, s.country, s.city, location, s.platform,
                 LOWER(m.item_name), s.collected_at
        """
    ).fetchall()
    grouped: dict[tuple[str, str, str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    display_names: dict[tuple[str, str, str, str, str, str], str] = {}
    seen_snapshots: dict[tuple[str, str, str, str, str, str], set[int]] = defaultdict(set)
    for snapshot_id, restaurant, country, city, location, platform, item_name, price, collected_at in rows:
        if not _is_positive_finite(price) or not item_name:
            continue
        normalized = database._normalize_name(item_name)
        key = (restaurant, country, city, location, platform, normalized)
        if snapshot_id in seen_snapshots[key]:
            continue
        seen_snapshots[key].add(snapshot_id)
        grouped[key].append({"collected_at": collected_at, "price": price})
        display_names.setdefault(key, item_name)
    output = []
    for key, observations in sorted(grouped.items()):
        volatility = calculate_price_volatility(observations)
        if volatility["minimum_change"] is not None:
            volatility["minimum_change"] = json.dumps(volatility["minimum_change"])
            volatility["maximum_change"] = json.dumps(volatility["maximum_change"])
        output.append(
            {
                "restaurant": key[0],
                "country": key[1],
                "city": key[2],
                "location": key[3],
                "platform": key[4],
                "item": display_names[key],
                **volatility,
            }
        )
    return output


def export_analytics(
    *,
    database_path: str | Path,
    output_dir: str | Path,
    include_legacy: bool = False,
) -> tuple[Path, Path]:
    db_path = Path(database_path)
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    suffix = "_including_legacy" if include_legacy else ""
    parity_path = target_dir / f"menu_parity{suffix}.csv"
    volatility_path = target_dir / f"price_volatility{suffix}.csv"
    conn = _readonly_connection(db_path)
    try:
        history_scope = (
            "includes legacy snapshots without run records"
            if include_legacy
            else "successful snapshots with collection-run records"
        )
        _write_csv(
            parity_path,
            (
                "restaurant", "country", "city", "location", "matched_count",
                "union_count", "parity_rate", "talabat_only_count", "noon_only_count",
                "history_scope",
            ),
            [
                {**row, "history_scope": history_scope}
                for row in _export_parity(conn, include_legacy=include_legacy)
            ],
        )
        _write_csv(
            volatility_path,
            (
                "restaurant", "country", "city", "location", "platform", "item",
                "status", "snapshot_count", "span_days", "coefficient_of_variation",
                "minimum_price", "maximum_price", "minimum_change", "maximum_change",
                "history_scope",
            ),
            [
                {**row, "history_scope": history_scope}
                for row in _export_volatility(conn, include_legacy=include_legacy)
            ],
        )
    finally:
        conn.close()
    return parity_path, volatility_path


def _write_csv(path: Path, fields: tuple[str, ...], rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export read-only menu analytics to CSV")
    parser.add_argument("--db", type=Path, default=Path(database.DB_NAME))
    parser.add_argument("--output-dir", type=Path, default=Path("reports"))
    parser.add_argument(
        "--include-legacy",
        action="store_true",
        help="Include snapshots without collection-run records; default excludes them.",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    try:
        parity_path, volatility_path = export_analytics(
            database_path=args.db,
            output_dir=args.output_dir,
            include_legacy=args.include_legacy,
        )
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"Analytics export failed: {exc}")
        return 1
    print(f"Wrote {parity_path} and {volatility_path}")
    if args.include_legacy:
        print("Results include legacy snapshots without run records.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
