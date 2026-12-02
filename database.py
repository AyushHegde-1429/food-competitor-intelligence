import json
import math
import os
import re
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from statistics import median
from typing import Any, Callable


DB_NAME = os.environ.get("CARTLY_DB_PATH") or "food_competitor.db"
SQLITE_BUSY_TIMEOUT_MS = 5000
PROMOTIONAL_MENU_SECTION_LABELS = (
    "Picks for you",
    "Offers",
    "All Time Favorites",
)
_PROMOTIONAL_MENU_SECTION_KEYS = {
    re.sub(r"[^a-z0-9]+", " ", label.casefold()).strip()
    for label in PROMOTIONAL_MENU_SECTION_LABELS
}


def connect_database() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_NAME, timeout=SQLITE_BUSY_TIMEOUT_MS / 1000)
    conn.execute(f"PRAGMA busy_timeout = {SQLITE_BUSY_TIMEOUT_MS}")
    return conn


def _valid_price_sql(price_expression: str) -> str:
    return (
        f"typeof({price_expression}) IN ('integer', 'real') "
        f"AND {price_expression} > 0 AND {price_expression} < 1.0e308"
    )


def _ensure_column(conn: sqlite3.Connection, table_name: str, column_name: str, column_definition: str) -> None:
    columns = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    if any(column[1] == column_name for column in columns):
        return
    conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_definition}")


def conn_execute(query: str, params: tuple[Any, ...] = ()) -> sqlite3.Cursor:
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(query, params)
    conn.commit()
    conn.close()
    return cursor


def create_database() -> None:
    conn = connect_database()
    cursor = conn.cursor()
    cursor.execute("PRAGMA journal_mode = WAL")
    cursor.execute("PRAGMA foreign_keys = ON")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS restaurant_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            platform TEXT NOT NULL,
            country TEXT NOT NULL,
            city TEXT NOT NULL,
            restaurant TEXT NOT NULL,
            location TEXT,
            rating REAL,
            delivery_fee_aed REAL,
            service_fee_aed REAL,
            discount_aed REAL,
            eta_minutes TEXT,
            collected_at TEXT NOT NULL,
            restaurant_status TEXT,
            busy_status TEXT,
            store_open INTEGER,
            promotion_text TEXT,
            promotion_type TEXT,
            raw_status TEXT,
            menu_status TEXT,
            completeness_status TEXT,
            compared_to_snapshot_id INTEGER,
            name_retention_ratio REAL,
            completeness_reason TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS item_prices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            snapshot_id INTEGER NOT NULL,
            item_name TEXT NOT NULL,
            price_aed REAL,
            FOREIGN KEY (snapshot_id)
                REFERENCES restaurant_snapshots(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS menu_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            snapshot_id INTEGER NOT NULL,
            item_name TEXT NOT NULL,
            price_aed REAL,
            category TEXT,
            available INTEGER,
            platform_item_id TEXT,
            FOREIGN KEY (snapshot_id)
                REFERENCES restaurant_snapshots(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS menu_item_categories (
            menu_item_id INTEGER NOT NULL,
            label TEXT NOT NULL,
            UNIQUE (menu_item_id, label),
            FOREIGN KEY (menu_item_id) REFERENCES menu_items(id)
        )
    """)
    cursor.execute("""
        INSERT OR IGNORE INTO menu_item_categories (menu_item_id, label)
        SELECT id, category FROM menu_items
        WHERE category IS NOT NULL AND TRIM(category) != ''
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS rejected_menu_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            snapshot_id INTEGER NOT NULL,
            source_index INTEGER NOT NULL,
            platform_item_id TEXT,
            name TEXT NOT NULL,
            raw_price TEXT,
            reason TEXT NOT NULL,
            FOREIGN KEY (snapshot_id) REFERENCES restaurant_snapshots(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS collection_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            platform TEXT NOT NULL,
            country TEXT NOT NULL,
            city TEXT NOT NULL,
            restaurant TEXT NOT NULL,
            location TEXT,
            started_at TEXT NOT NULL,
            completed_at TEXT,
            duration_seconds REAL,
            status TEXT NOT NULL,
            snapshot_id INTEGER,
            items_collected INTEGER,
            error_message TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS scheduler_heartbeat (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            last_run_at TEXT,
            targets_ok INTEGER NOT NULL,
            targets_failed INTEGER NOT NULL,
            blocked_hosts TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS canonical_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            restaurant TEXT NOT NULL,
            canonical_name TEXT NOT NULL,
            normalized_name TEXT NOT NULL,
            category TEXT,
            created_at TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS item_mappings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            canonical_item_id INTEGER NOT NULL,
            platform TEXT NOT NULL,
            platform_item_name TEXT NOT NULL,
            normalized_name TEXT NOT NULL,
            match_method TEXT NOT NULL,
            confidence REAL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT,
            FOREIGN KEY (canonical_item_id)
                REFERENCES canonical_items(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS checkout_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            platform TEXT NOT NULL,
            restaurant TEXT NOT NULL,
            location TEXT,
            cartly_known_total REAL,
            actual_checkout_total REAL,
            difference REAL,
            difference_percentage REAL,
            classification TEXT NOT NULL,
            reason TEXT,
            created_at TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saved_baskets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            basket_name TEXT NOT NULL,
            restaurant TEXT NOT NULL,
            country TEXT NOT NULL,
            city TEXT NOT NULL,
            location TEXT NOT NULL,
            items_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saved_basket_comparisons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            basket_id INTEGER NOT NULL,
            comparison_json TEXT NOT NULL,
            basket_items_json TEXT NOT NULL,
            compared_at TEXT NOT NULL,
            FOREIGN KEY (basket_id) REFERENCES saved_baskets(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS basket_alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            basket_id INTEGER NOT NULL,
            alert_threshold_pct REAL,
            alert_direction TEXT DEFAULT 'lower',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (basket_id) REFERENCES saved_baskets(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS fee_observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            snapshot_id INTEGER,
            platform TEXT NOT NULL,
            country TEXT NOT NULL,
            city TEXT NOT NULL,
            restaurant TEXT NOT NULL,
            location TEXT,
            delivery_fee_aed REAL,
            service_fee_aed REAL,
            discount_aed REAL,
            collected_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS availability_observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            snapshot_id INTEGER,
            platform TEXT NOT NULL,
            country TEXT NOT NULL,
            city TEXT NOT NULL,
            restaurant TEXT NOT NULL,
            location TEXT,
            item_name TEXT NOT NULL,
            category TEXT,
            available INTEGER,
            collected_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS promotions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            snapshot_id INTEGER,
            platform TEXT NOT NULL,
            country TEXT NOT NULL,
            city TEXT NOT NULL,
            restaurant TEXT NOT NULL,
            location TEXT,
            promotion_text TEXT,
            promotion_type TEXT,
            discount_aed REAL,
            collected_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    _ensure_column(conn, "restaurant_snapshots", "restaurant_status", "TEXT")
    _ensure_column(conn, "restaurant_snapshots", "busy_status", "TEXT")
    _ensure_column(conn, "restaurant_snapshots", "store_open", "INTEGER")
    _ensure_column(conn, "restaurant_snapshots", "promotion_text", "TEXT")
    _ensure_column(conn, "restaurant_snapshots", "promotion_type", "TEXT")
    _ensure_column(conn, "restaurant_snapshots", "raw_status", "TEXT")
    _ensure_column(conn, "restaurant_snapshots", "menu_status", "TEXT")
    _ensure_column(conn, "restaurant_snapshots", "completeness_status", "TEXT")
    _ensure_column(conn, "restaurant_snapshots", "compared_to_snapshot_id", "INTEGER")
    _ensure_column(conn, "restaurant_snapshots", "name_retention_ratio", "REAL")
    _ensure_column(conn, "restaurant_snapshots", "completeness_reason", "TEXT")
    cursor.execute(
        "UPDATE restaurant_snapshots SET completeness_status = 'unknown' "
        "WHERE completeness_status IS NULL"
    )
    _ensure_column(conn, "checkout_feedback", "country", "TEXT")
    _ensure_column(conn, "checkout_feedback", "city", "TEXT")
    _ensure_column(conn, "checkout_feedback", "requested_items_json", "TEXT")
    _ensure_column(conn, "checkout_feedback", "checkout_timestamp", "TEXT")
    _ensure_column(conn, "checkout_feedback", "validation_source", "TEXT")
    _ensure_column(conn, "checkout_feedback", "absolute_difference", "REAL")
    _ensure_column(conn, "checkout_feedback", "absolute_percentage_difference", "REAL")
    _ensure_column(conn, "checkout_feedback", "direction", "TEXT")
    _ensure_column(conn, "checkout_feedback", "validation_reason", "TEXT")
    _ensure_column(conn, "checkout_feedback", "validation_classification", "TEXT")
    _ensure_column(conn, "checkout_feedback", "cartly_components_json", "TEXT")
    _ensure_column(conn, "checkout_feedback", "actual_components_json", "TEXT")
    _ensure_column(conn, "checkout_feedback", "component_differences_json", "TEXT")
    _ensure_column(conn, "saved_baskets", "last_comparison_json", "TEXT")
    _ensure_column(conn, "saved_baskets", "last_compared_at", "TEXT")

    conn.commit()
    conn.close()


def normalize_item_name(name: str) -> str:
    if name is None:
        return ""
    text = str(name).strip().lower()
    text = text.replace("&", " and ")
    text = re.sub(r"[\/_\\]+", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _distinct_menu_item_key(
    platform_item_id: Any,
    item_name: Any,
    row_id: Any,
) -> str:
    if platform_item_id is not None and str(platform_item_id).strip():
        return f"id:{str(platform_item_id).strip()}"
    normalized_name = normalize_item_name(str(item_name or ""))
    return f"name:{normalized_name}" if normalized_name else f"row:{row_id}"


def _distinct_menu_item_counts(conn: sqlite3.Connection) -> dict[int, int]:
    keys_by_snapshot: defaultdict[int, set[str]] = defaultdict(set)
    rows = conn.execute(
        "SELECT id, snapshot_id, item_name, platform_item_id FROM menu_items"
    ).fetchall()
    for row in rows:
        keys_by_snapshot[row["snapshot_id"]].add(
            _distinct_menu_item_key(
                row["platform_item_id"], row["item_name"], row["id"],
            )
        )
    return {snapshot_id: len(keys) for snapshot_id, keys in keys_by_snapshot.items()}


def _is_promotional_menu_section(label: Any) -> bool:
    normalized = re.sub(r"[^a-z0-9]+", " ", str(label or "").casefold()).strip()
    return normalized in _PROMOTIONAL_MENU_SECTION_KEYS


def _current_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(numeric) or math.isinf(numeric):
        return None
    return numeric


def _menu_item_price_identity(value: Any) -> tuple[str, str]:
    try:
        numeric = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return "raw", str(value)
    if numeric.is_finite():
        return "number", str(numeric.normalize())
    return "raw", str(value)


def _classify_checkout_feedback(*, cartly_known_total: float | None, actual_checkout_total: float | None) -> str:
    if cartly_known_total is None or actual_checkout_total is None:
        return "unknown"
    difference = float(actual_checkout_total) - float(cartly_known_total)
    if abs(difference) < 1e-9:
        return "matched"
    if difference > 0:
        return "higher_than_estimate"
    return "lower_than_estimate"


def record_collection_run(
    *,
    platform: str,
    country: str,
    city: str,
    restaurant: str,
    location: str | None,
    started_at: str,
    completed_at: str | None,
    duration_seconds: float | None,
    status: str,
    snapshot_id: int | None,
    items_collected: int = 0,
    error_message: str | None = None,
) -> dict[str, Any]:
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO collection_runs (
            platform, country, city, restaurant, location, started_at,
            completed_at, duration_seconds, status, snapshot_id,
            items_collected, error_message
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            platform,
            country,
            city,
            restaurant,
            location,
            started_at,
            completed_at,
            duration_seconds,
            status,
            snapshot_id,
            items_collected,
            error_message,
        ),
    )
    row_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return {
        "id": row_id,
        "platform": platform,
        "country": country,
        "city": city,
        "restaurant": restaurant,
        "location": location,
        "started_at": started_at,
        "completed_at": completed_at,
        "duration_seconds": duration_seconds,
        "status": status,
        "snapshot_id": snapshot_id,
        "items_collected": items_collected,
        "error_message": error_message,
    }


def get_collection_runs(*, limit: int = 50) -> list[dict[str, Any]]:
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM collection_runs ORDER BY started_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_latest_usable_snapshots(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return the newest snapshot per identity, excluding failed-run snapshots."""
    previous_row_factory = conn.row_factory
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            WITH usable_snapshots AS (
                SELECT s.*,
                       ROW_NUMBER() OVER (
                           PARTITION BY
                               LOWER(TRIM(s.platform)),
                               LOWER(CASE WHEN LOWER(TRIM(s.restaurant)) = 'saravana bhavan'
                                          THEN 'saravanaa bhavan' ELSE TRIM(s.restaurant) END),
                               LOWER(TRIM(COALESCE(s.country, ''))),
                               LOWER(TRIM(COALESCE(s.city, ''))),
                               LOWER(TRIM(COALESCE(s.location, '')))
                           ORDER BY s.collected_at DESC, s.id DESC
                       ) AS snapshot_rank
                FROM restaurant_snapshots s
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM collection_runs r
                    WHERE r.snapshot_id = s.id
                      AND LOWER(TRIM(r.status)) IN ('failed', 'error')
                )
                  AND EXISTS (
                      SELECT 1
                      FROM menu_items mi
                      WHERE mi.snapshot_id = s.id
                  )
            )
            SELECT *
            FROM usable_snapshots
            WHERE snapshot_rank = 1
            """
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.row_factory = previous_row_factory


COLLECTION_STALE_DAYS = 7
SNAPSHOT_STALE_DAYS = 30
COLLECTION_FAILURE_STREAK_THRESHOLD = 3


def get_collection_health_report(
    *, platform: str | None = None, restaurant: str | None = None,
    country: str | None = None, city: str | None = None, location: str | None = None,
) -> dict[str, Any]:
    """Summarize persisted collection outcomes and report deterministic health findings."""
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    issues: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    stale_collection_cutoff = now - timedelta(days=COLLECTION_STALE_DAYS)
    stale_snapshot_cutoff = now - timedelta(days=SNAPSHOT_STALE_DAYS)

    def query_filters(alias: str) -> tuple[str, list[Any]]:
        clauses: list[str] = []
        parameters: list[Any] = []
        if platform:
            clauses.append(f"LOWER({alias}.platform) = LOWER(?)")
            parameters.append(platform)
        if restaurant:
            clauses.append(
                f"LOWER(CASE WHEN LOWER({alias}.restaurant) = 'saravana bhavan' "
                f"THEN 'saravanaa bhavan' ELSE {alias}.restaurant END) = LOWER(?)"
            )
            parameters.append(_canonical_restaurant(restaurant))
        for column, value in (("country", country), ("city", city)):
            if value:
                clauses.append(f"LOWER({alias}.{column}) = LOWER(?)")
                parameters.append(value)
        if location is not None:
            clauses.append(f"LOWER(COALESCE({alias}.location, '')) = LOWER(?)")
            parameters.append(location)
        return (" AND ".join(clauses), parameters)

    def identity(row: sqlite3.Row | dict[str, Any]) -> tuple[str, str, str, str, str]:
        return (
            str(row["platform"] or "").strip().casefold(),
            _canonical_restaurant(str(row["restaurant"] or "")).casefold(),
            str(row["country"] or "").strip().casefold(),
            str(row["city"] or "").strip().casefold(),
            str(row["location"] or "").strip().casefold(),
        )

    def issue(issue_type: str, message: str, severity: str, context: dict[str, Any], **details: Any) -> None:
        issues.append({
            "status": "open", "severity": severity,
            "restaurant": context.get("restaurant"), "platform": context.get("platform"),
            "location": context.get("location"), "snapshot_id": details.get("snapshot_id"),
            "issue_type": issue_type, "message": message, **details,
        })

    try:
        runs_where, runs_values = query_filters("r")
        runs = conn.execute(
            "SELECT r.* FROM collection_runs r "
            + (f"WHERE {runs_where} " if runs_where else "")
            + "ORDER BY r.started_at, r.id",
            runs_values,
        ).fetchall()
        snapshots_where, snapshots_values = query_filters("s")
        snapshots = conn.execute(
            "SELECT s.* FROM restaurant_snapshots s "
            + (f"WHERE {snapshots_where} " if snapshots_where else "")
            + "ORDER BY s.collected_at, s.id",
            snapshots_values,
        ).fetchall()
        latest_usable_snapshot_ids = {
            row["id"] for row in get_latest_usable_snapshots(conn)
        }
        run_snapshot_ids = sorted({row["snapshot_id"] for row in runs if row["snapshot_id"] is not None})
        linked_snapshots_by_id: dict[int, sqlite3.Row] = {}
        if run_snapshot_ids:
            placeholders = ",".join("?" for _ in run_snapshot_ids)
            linked_snapshots_by_id = {
                row["id"]: row
                for row in conn.execute(
                    f"SELECT * FROM restaurant_snapshots WHERE id IN ({placeholders})",
                    run_snapshot_ids,
                ).fetchall()
            }
        menu_counts = {
            row["snapshot_id"]: row["item_count"]
            for row in conn.execute("SELECT snapshot_id, COUNT(*) AS item_count FROM menu_items GROUP BY snapshot_id")
        }
        distinct_menu_counts = _distinct_menu_item_counts(conn)
        legacy_item_counts = {
            row["snapshot_id"]: row["item_count"]
            for row in conn.execute(
                f"SELECT snapshot_id, COUNT(*) AS item_count FROM item_prices "
                f"WHERE {_valid_price_sql('price_aed')} GROUP BY snapshot_id"
            )
        }
        snapshot_item_counts = {
            snapshot["id"]: distinct_menu_counts.get(snapshot["id"], 0) or legacy_item_counts.get(snapshot["id"], 0)
            for snapshot in snapshots
        }
        for snapshot_id in linked_snapshots_by_id:
            snapshot_item_counts.setdefault(
                snapshot_id, distinct_menu_counts.get(snapshot_id, 0) or legacy_item_counts.get(snapshot_id, 0)
            )

        contexts: dict[tuple[str, str, str, str, str], dict[str, Any]] = {}
        runs_by_identity: dict[tuple[str, str, str, str, str], list[sqlite3.Row]] = defaultdict(list)
        snapshots_by_identity: dict[tuple[str, str, str, str, str], list[sqlite3.Row]] = defaultdict(list)
        for row in runs:
            key = identity(row)
            contexts[key] = {name: row[name] for name in ("platform", "restaurant", "country", "city", "location")}
            runs_by_identity[key].append(row)
        for row in snapshots:
            key = identity(row)
            contexts.setdefault(key, {name: row[name] for name in ("platform", "restaurant", "country", "city", "location")})
            snapshots_by_identity[key].append(row)

        from configurations import CONFIGURATION_CATALOG, configuration_status, is_executable

        configured_platforms: dict[tuple[str, str, str, str], set[str]] = defaultdict(set)
        configured_labels: dict[tuple[str, str, str, str], dict[str, str]] = {}
        configuration_status_by_identity: dict[tuple[str, str, str, str, str], str] = {}
        for configuration in CONFIGURATION_CATALOG:
            if platform and configuration.platform.casefold() != platform.casefold():
                continue
            if restaurant and _canonical_restaurant(configuration.restaurant).casefold() != _canonical_restaurant(restaurant).casefold():
                continue
            if country and configuration.country.casefold() != country.casefold():
                continue
            if city and configuration.city.casefold() != city.casefold():
                continue
            if location is not None and (configuration.location or "").casefold() != location.casefold():
                continue
            config_key = (
                _canonical_restaurant(configuration.restaurant).casefold(),
                configuration.country.casefold(), configuration.city.casefold(),
                (configuration.location or "").casefold(),
            )
            config_identity = (configuration.platform.casefold(), *config_key)
            config_state = configuration_status(configuration)
            configuration_status_by_identity[config_identity] = config_state
            config_label = {
                "platform": configuration.platform, "restaurant": configuration.restaurant,
                "country": configuration.country, "city": configuration.city,
                "location": configuration.location,
            }
            contexts.setdefault(config_identity, {
                "platform": configuration.platform, "restaurant": configuration.restaurant,
                "country": configuration.country, "city": configuration.city,
                "location": configuration.location,
            })
            if is_executable(configuration):
                configured_platforms[config_key].add(configuration.platform.casefold())
                configured_labels[(configuration.platform.casefold(), *config_key)] = config_label
            elif config_state != "executable":
                issue("not_executable_target", "Catalog target is configured or planned but has no executable collector configuration.",
                      "info", config_label, configuration_status=config_state)

        all_item_count_drops: list[dict[str, Any]] = []
        latest_success_by_context: dict[tuple[str, str, str, str, str], tuple[datetime, str, str]] = {}
        latest_snapshot_by_context: dict[tuple[str, str, str, str, str], tuple[datetime, str, int]] = {}
        latest_snapshot_row_by_context: dict[tuple[str, str, str, str, str], sqlite3.Row] = {}
        for key, context in contexts.items():
            identity_runs = runs_by_identity.get(key, [])
            identity_snapshots = snapshots_by_identity.get(key, [])
            for run in identity_runs:
                run_time = _parse_snapshot_time(run["completed_at"] or run["started_at"])
                status = str(run["status"] or "").casefold()
                if status in {"success", "succeeded", "ok"} and run_time is not None:
                    current = latest_success_by_context.get(key)
                    if current is None or run_time > current[0]:
                        latest_success_by_context[key] = (run_time, run["completed_at"] or run["started_at"], "collection_run")
                collected_count = _safe_float(run["items_collected"])
                if status == "success" and collected_count is not None and collected_count <= 0:
                    snapshot = next((row for row in identity_snapshots if row["id"] == run["snapshot_id"]), None)
                    if snapshot is None:
                        issue("empty_successful_collection", "A successful run reported zero collected items and has no linked snapshot.", "error", context,
                              collection_run_id=run["id"], started_at=run["started_at"], snapshot_id=run["snapshot_id"],
                              reason="successful_run_without_snapshot")
                    else:
                        condition = _snapshot_menu_condition(
                            snapshot, menu_count=menu_counts.get(snapshot["id"], 0),
                            legacy_item_count=legacy_item_counts.get(snapshot["id"], 0),
                        )
                        if condition == "closed_or_unavailable_menu":
                            issue("closed_menu_collection", "Collection succeeded while the source reported the restaurant closed/unavailable.", "info", context,
                                  collection_run_id=run["id"], snapshot_id=snapshot["id"], reason=condition)
                        elif condition == "source_returned_empty_menu":
                            issue("empty_successful_collection", "Collection succeeded and the source explicitly returned an empty menu.", "warning", context,
                                  collection_run_id=run["id"], snapshot_id=snapshot["id"], reason=condition)
                        elif condition == "legacy_partial_snapshot":
                            issue("legacy_item_prices_only", "Collection output has requested-item prices but no full menu rows.", "info", context,
                                  collection_run_id=run["id"], snapshot_id=snapshot["id"], reason=condition)
                        else:
                            issue("empty_successful_collection", "Successful collection produced no menu or requested-item prices; source state is unknown.", "warning", context,
                                  collection_run_id=run["id"], snapshot_id=snapshot["id"], reason=condition)
                if status == "partial":
                    issue("partial_collection_run", "Collection run completed with partial status.", "warning", context,
                          collection_run_id=run["id"], started_at=run["started_at"], snapshot_id=run["snapshot_id"])
                if status in {"failed", "error"}:
                    message = run["error_message"] or "Collection run failed."
                    parser_failure = "parser_error:" in message.casefold()
                    issue("parser_failure" if parser_failure else "failed_collection_run", message,
                          "error" if parser_failure else "warning", context,
                          collection_run_id=run["id"], started_at=run["started_at"],
                          snapshot_id=run["snapshot_id"],
                          reason="parser_failure" if parser_failure else "collector_or_source_failure")

                if run["snapshot_id"] is not None and snapshot_item_counts.get(run["snapshot_id"], 0) == 0 and status in {"success", "succeeded", "ok"}:
                    snapshot = next((row for row in identity_snapshots if row["id"] == run["snapshot_id"]), None)
                    condition = _snapshot_menu_condition(
                        snapshot or {}, menu_count=menu_counts.get(run["snapshot_id"], 0),
                        legacy_item_count=legacy_item_counts.get(run["snapshot_id"], 0),
                    )
                    if condition in {"closed_or_unavailable_menu", "source_returned_empty_menu"}:
                        issue("empty_snapshot_output", "Successful collection produced no full menu rows.",
                              "info" if condition == "closed_or_unavailable_menu" else "warning", context,
                              collection_run_id=run["id"], snapshot_id=run["snapshot_id"], reason=condition)
                    elif condition != "legacy_partial_snapshot":
                        issue("empty_snapshot_output", "Successful collection produced a snapshot without source item rows.", "warning", context,
                              collection_run_id=run["id"], snapshot_id=run["snapshot_id"], reason=condition)

            for snapshot in identity_snapshots:
                snapshot_time = _parse_snapshot_time(snapshot["collected_at"])
                if snapshot_time is None:
                    continue
                if snapshot["id"] in latest_usable_snapshot_ids:
                    current_snapshot = latest_snapshot_by_context.get(key)
                    if current_snapshot is None or snapshot_time > current_snapshot[0]:
                        latest_snapshot_by_context[key] = (snapshot_time, snapshot["collected_at"], snapshot["id"])
                        latest_snapshot_row_by_context[key] = snapshot
                count = snapshot_item_counts.get(snapshot["id"], 0)
                if snapshot_time < stale_snapshot_cutoff:
                    issue("stale_snapshot", f"Snapshot is older than {SNAPSHOT_STALE_DAYS} days.", "warning", context,
                          snapshot_id=snapshot["id"], collected_at=snapshot["collected_at"])

            valid_snapshots = [
                (snapshot, _parse_snapshot_time(snapshot["collected_at"]))
                for snapshot in identity_snapshots
            ]
            valid_snapshots = [(snapshot, timestamp) for snapshot, timestamp in valid_snapshots if timestamp is not None]
            valid_snapshots.sort(key=lambda pair: (pair[1], pair[0]["id"]))
            for position, (snapshot, _) in enumerate(valid_snapshots):
                if position == 0:
                    continue
                recent_counts = [snapshot_item_counts.get(previous["id"], 0) for previous, _ in valid_snapshots[max(0, position - 5):position]]
                baseline = median(recent_counts) if recent_counts else 0
                item_count = snapshot_item_counts.get(snapshot["id"], 0)
                if baseline >= 5 and item_count < baseline * 0.5:
                    finding = {
                        **context, "snapshot_id": snapshot["id"], "item_count": item_count,
                        "recent_median_item_count": baseline,
                    }
                    all_item_count_drops.append(finding)
                    issue("sudden_item_count_drop", "Snapshot item count fell below half of the recent median.", "warning", context,
                          snapshot_id=snapshot["id"], item_count=item_count, recent_median_item_count=baseline)

        for key, context in contexts.items():
            success = latest_success_by_context.get(key)
            snapshot = latest_snapshot_by_context.get(key)
            if snapshot is not None and (success is None or snapshot[0] > success[0]):
                success = (snapshot[0], snapshot[1], "snapshot")
                latest_success_by_context[key] = success
            if success is None:
                if runs_by_identity.get(key):
                    issue("no_successful_collection", "No successful collection timestamp is available for this target.", "error", context)
            elif success[0] < stale_collection_cutoff:
                issue("stale_restaurant", f"No successful collection has occurred within {COLLECTION_STALE_DAYS} days.", "warning", context,
                      latest_successful_collection=success[1], timestamp_source=success[2])

        coverage_by_target: dict[tuple[str, str, str, str], dict[str, Any]] = {}
        for key, expected in configured_platforms.items():
            restaurant_key, country_key, city_key, location_key = key
            target_identities = [
                candidate for candidate in contexts
                if candidate[1:] == (restaurant_key, country_key, city_key, location_key)
            ]
            recently_collected = {
                candidate[0] for candidate in target_identities
                if candidate in latest_success_by_context and latest_success_by_context[candidate][0] >= stale_collection_cutoff
            }
            missing_platforms = sorted(expected - recently_collected)
            target_labels = next((
                label for label_key, label in configured_labels.items()
                if label_key[1:] == key
            ), None)
            coverage_by_target[key] = {
                **(target_labels or {}),
                "expected_platforms": sorted(expected),
                "recent_successful_platforms": sorted(recently_collected),
                "missing_platforms": missing_platforms,
                "status": "partial" if missing_platforms else "complete",
            }
            if missing_platforms:
                for missing_platform in missing_platforms:
                    context = configured_labels.get((missing_platform, *key)) or target_labels or {
                        "restaurant": restaurant_key, "country": country_key,
                        "city": city_key, "location": location_key, "platform": missing_platform,
                    }
                    issue("partial_platform_coverage", "A configured platform lacks a recent successful collection.", "warning", context,
                          missing_platform=missing_platform, expected_platforms=sorted(expected),
                          missing_platforms=missing_platforms)

        by_identity_summaries: dict[tuple[str, str, str, str, str], dict[str, Any]] = {}
        status_sets: dict[tuple[str, str, str, str, str], list[str]] = {}
        for key, context in contexts.items():
            identity_runs = runs_by_identity.get(key, [])
            statuses = [str(run["status"] or "").casefold() for run in identity_runs]
            status_sets[key] = statuses
            successes = sum(status in {"success", "succeeded", "ok"} for status in statuses)
            failures = sum(status in {"failed", "error"} for status in statuses)
            partials = sum(status == "partial" for status in statuses)
            durations = [value for run in identity_runs if (value := _safe_float(run["duration_seconds"])) is not None and value >= 0]
            collected_items = [int(run["items_collected"]) for run in identity_runs if run["items_collected"] is not None and str(run["items_collected"]).isdigit()]
            output_runs = []
            for run in reversed(identity_runs[-10:]):
                snapshot_count = 1 if run["snapshot_id"] is not None else 0
                actual_item_count = snapshot_item_counts.get(run["snapshot_id"]) if run["snapshot_id"] is not None else None
                output_runs.append({
                    "run_id": run["id"], "status": run["status"], "started_at": run["started_at"],
                    "completed_at": run["completed_at"], "duration_seconds": run["duration_seconds"],
                    "snapshot_id": run["snapshot_id"], "snapshots_produced": snapshot_count,
                    "items_collected": run["items_collected"], "snapshot_menu_item_count": actual_item_count,
                })
            success = latest_success_by_context.get(key)
            latest_failed = max(
                (run for run in identity_runs if str(run["status"] or "").casefold() in {"failed", "error"}),
                key=lambda run: _parse_snapshot_time(run["completed_at"] or run["started_at"]) or datetime.min.replace(tzinfo=timezone.utc),
                default=None,
            )
            failed_time = (latest_failed["completed_at"] or latest_failed["started_at"]) if latest_failed else None
            summary = {
                **context,
                "configuration_status": configuration_status_by_identity.get(key, "not_configured"),
                "total_runs": len(identity_runs), "successful_runs": successes,
                "failed_runs": failures, "partial_runs": partials,
                "success_rate": successes / len(identity_runs) if identity_runs else None,
                "failure_rate": failures / len(identity_runs) if identity_runs else None,
                "latest_successful_collection": success[1] if success else None,
                "latest_successful_collection_source": success[2] if success else None,
                "latest_failed_collection": failed_time,
                "average_duration_seconds": sum(durations) / len(durations) if durations else None,
                "snapshots_produced": sum(run["snapshot_id"] is not None for run in identity_runs),
                "items_produced": sum(collected_items) if collected_items else None,
                "snapshot_count": len(snapshots_by_identity.get(key, [])),
                "recent_runs": output_runs,
            }
            by_identity_summaries[key] = summary

        def aggregate(summaries: list[dict[str, Any]], all_runs: list[sqlite3.Row]) -> dict[str, Any]:
            statuses = [str(run["status"] or "").casefold() for run in all_runs]
            success_count = sum(status in {"success", "succeeded", "ok"} for status in statuses)
            failed_count = sum(status in {"failed", "error"} for status in statuses)
            partial_count = sum(status == "partial" for status in statuses)
            durations = [value for run in all_runs if (value := _safe_float(run["duration_seconds"])) is not None and value >= 0]
            item_counts = [int(run["items_collected"]) for run in all_runs if run["items_collected"] is not None and str(run["items_collected"]).isdigit()]
            failures = [run for run in all_runs if str(run["status"] or "").casefold() in {"failed", "error"}]
            successful_summaries = [summary for summary in summaries if summary["latest_successful_collection"]]
            latest_successful_summary = max(
                successful_summaries,
                key=lambda summary: _parse_snapshot_time(summary["latest_successful_collection"]) or datetime.min.replace(tzinfo=timezone.utc),
                default=None,
            )
            return {
                "total_runs": len(all_runs), "successful_runs": success_count,
                "failed_runs": failed_count, "partial_runs": partial_count,
                "success_rate": success_count / len(all_runs) if all_runs else None,
                "failure_rate": failed_count / len(all_runs) if all_runs else None,
                "latest_successful_collection": latest_successful_summary["latest_successful_collection"] if latest_successful_summary else None,
                "latest_successful_collection_source": latest_successful_summary["latest_successful_collection_source"] if latest_successful_summary else None,
                "latest_failed_collection": max((run["completed_at"] or run["started_at"] for run in failures),
                                                 key=lambda value: _parse_snapshot_time(value) or datetime.min.replace(tzinfo=timezone.utc), default=None),
                "average_duration_seconds": sum(durations) / len(durations) if durations else None,
                "snapshots_produced": sum(run["snapshot_id"] is not None for run in all_runs),
                "items_produced": sum(item_counts) if item_counts else None,
                "restaurants_monitored": len(summaries),
            }

        all_statuses = [str(run["status"] or "").casefold() for run in runs]
        trailing_failures_by_identity = {}
        for key, identity_runs in runs_by_identity.items():
            ordered = sorted(identity_runs, key=lambda run: (_parse_snapshot_time(run["started_at"]) or datetime.min.replace(tzinfo=timezone.utc), run["id"]))
            streak = 0
            for run in reversed(ordered):
                if str(run["status"] or "").casefold() not in {"failed", "error", "partial"}:
                    break
                streak += 1
            trailing_failures_by_identity[key] = streak
            if streak >= COLLECTION_FAILURE_STREAK_THRESHOLD:
                issue("repeated_collection_failures", f"The last {streak} collection attempts failed or were partial.", "error", contexts[key],
                      consecutive_attempts=streak)

        platform_groups: dict[str, list[tuple[str, str, str, str, str]]] = defaultdict(list)
        restaurant_groups: dict[tuple[str, str, str, str], list[tuple[str, str, str, str, str]]] = defaultdict(list)
        for key in contexts:
            platform_groups[key[0]].append(key)
            restaurant_groups[key[1:]].append(key)
        per_platform = []
        for platform_key, identity_keys in sorted(platform_groups.items()):
            platform_runs = [run for key in identity_keys for run in runs_by_identity.get(key, [])]
            platform_summary = aggregate([by_identity_summaries[key] for key in identity_keys], platform_runs)
            platform_summary["platform"] = contexts[identity_keys[0]]["platform"]
            per_platform.append(platform_summary)
        per_restaurant = []
        for _, identity_keys in sorted(restaurant_groups.items()):
            context = contexts[identity_keys[0]]
            restaurant_runs = [run for key in identity_keys for run in runs_by_identity.get(key, [])]
            restaurant_summary = aggregate([by_identity_summaries[key] for key in identity_keys], restaurant_runs)
            restaurant_summary.update({name: context[name] for name in ("restaurant", "country", "city", "location")})
            per_restaurant.append(restaurant_summary)

        stale_restaurants = [
            {
                "restaurant": summary["restaurant"], "platform": summary["platform"],
                "country": summary["country"], "city": summary["city"], "location": summary["location"],
                "latest_successful_collection": summary["latest_successful_collection"],
            }
            for key, summary in by_identity_summaries.items()
            if summary["latest_successful_collection"] is not None
            and (parsed := _parse_snapshot_time(summary["latest_successful_collection"])) is not None
            and parsed < stale_collection_cutoff
        ]
        no_run_data = not runs and not snapshots
        if no_run_data:
            issue("no_collection_history", "No persisted collection runs or snapshots are available to assess health.", "warning", {})

        def findings_status(relevant: list[dict[str, Any]]) -> str:
            if any(item["severity"] == "error" for item in relevant):
                return "unhealthy"
            if any(item["severity"] == "warning" for item in relevant):
                return "warning"
            return "healthy"

        for key, summary in by_identity_summaries.items():
            relevant = [
                item for item in issues
                if str(item.get("platform") or "").casefold() == key[0]
                and _canonical_restaurant(str(item.get("restaurant") or "")).casefold() == key[1]
                and str(item.get("country") or "").casefold() == key[2]
                and str(item.get("city") or "").casefold() == key[3]
                and str(item.get("location") or "").casefold() == key[4]
            ]
            success_value = summary["latest_successful_collection"]
            parsed_success = _parse_snapshot_time(success_value)
            summary["stale"] = parsed_success is not None and parsed_success < stale_collection_cutoff
            summary["consecutive_failed_or_partial_attempts"] = trailing_failures_by_identity.get(key, 0)
            summary["health_status"] = findings_status(relevant)

            identity_runs = runs_by_identity.get(key, [])
            identity_snapshots = snapshots_by_identity.get(key, [])
            latest_run = identity_runs[-1] if identity_runs else None
            latest_snapshot = latest_snapshot_row_by_context.get(key)
            linked_snapshot = (
                linked_snapshots_by_id.get(latest_run["snapshot_id"])
                if latest_run and latest_run["snapshot_id"] is not None else None
            )
            latest_run_status = str(latest_run["status"] or "").casefold() if latest_run else None
            if linked_snapshot is not None and latest_run_status not in {"failed", "error"}:
                linked_time = _parse_snapshot_time(linked_snapshot["collected_at"])
                current_time = _parse_snapshot_time(latest_snapshot["collected_at"]) if latest_snapshot else None
                if current_time is None or (linked_time is not None and linked_time >= current_time):
                    latest_snapshot = linked_snapshot
            menu_count = menu_counts.get(latest_snapshot["id"], 0) if latest_snapshot else None
            legacy_item_count = legacy_item_counts.get(latest_snapshot["id"], 0) if latest_snapshot else None
            freshness = get_snapshot_freshness(latest_snapshot["collected_at"]) if latest_snapshot else None
            summary["freshness_status"] = freshness["freshness_status"] if freshness else None
            summary["latest_snapshot_id"] = latest_snapshot["id"] if latest_snapshot else None
            summary["latest_menu_item_count"] = (
                distinct_menu_counts.get(latest_snapshot["id"], 0)
                if latest_snapshot is not None else None
            )
            summary["latest_legacy_item_price_count"] = legacy_item_count
            summary["latest_menu_status"] = latest_snapshot["menu_status"] if latest_snapshot else None
            summary["latest_run_status"] = latest_run["status"] if latest_run else None
            summary["latest_run_error"] = latest_run["error_message"] if latest_run else None
            summary["latest_data_timestamp"] = latest_snapshot["collected_at"] if latest_snapshot else None
            summary["latest_data_source_snapshot_id"] = latest_snapshot["id"] if latest_snapshot else None
            if latest_snapshot is not None:
                summary["snapshot_count"] = max(summary["snapshot_count"], 1)

            if summary["configuration_status"] != "executable":
                target_status = "not_executable"
                target_reason = f"Catalog status is {summary['configuration_status']}; this target is not executable by the current collectors."
            elif summary["consecutive_failed_or_partial_attempts"] >= COLLECTION_FAILURE_STREAK_THRESHOLD:
                target_status = "repeated_collection_failures"
                target_reason = f"The last {summary['consecutive_failed_or_partial_attempts']} attempts failed or were partial."
            elif not identity_runs and not identity_snapshots:
                target_status = "never_collected"
                target_reason = "No persisted collection run or snapshot exists for this executable target."
                issue("never_collected_target", target_reason, "warning", summary)
            elif latest_snapshot and menu_count == 0 and (legacy_item_count or 0) > 0:
                target_status = "legacy_partial_snapshot"
                target_reason = "The latest snapshot has legacy item-price rows but no full-menu rows."
            elif latest_snapshot and menu_count == 0 and (
                latest_snapshot["store_open"] == 0 or str(latest_snapshot["menu_status"] or "").casefold() == "closed"
            ):
                target_status = "closed_or_unavailable_menu"
                target_reason = "The latest source snapshot records a closed or unavailable restaurant."
            elif latest_snapshot and menu_count == 0 and str(latest_snapshot["menu_status"] or "").casefold() == "empty":
                target_status = "empty_source_menu"
                target_reason = "Collection succeeded and explicitly returned an empty menu."
            elif latest_snapshot and menu_count == 0:
                target_status = "empty_menu_source_state_unknown"
                target_reason = "The latest snapshot has no menu rows, but source closure/emptiness is not recorded."
            elif latest_snapshot and freshness and freshness["freshness_status"] in {"fresh", "recent", "aging"}:
                target_status = "current_data"
                target_reason = f"The latest snapshot is {freshness['freshness_status']} under existing freshness thresholds."
            elif freshness and freshness["freshness_status"] == "stale":
                target_status = "successful_but_stale"
                target_reason = "A persisted snapshot exists but exceeds the existing stale freshness threshold."
            elif latest_run and str(latest_run["status"] or "").casefold() in {"failed", "error"}:
                if "parser_error:" in str(latest_run["error_message"] or "").casefold():
                    target_status = "parser_failure"
                    target_reason = latest_run["error_message"]
                else:
                    target_status = "collection_failed"
                    target_reason = latest_run["error_message"] or "The latest collection attempt failed."
            elif latest_run and str(latest_run["status"] or "").casefold() == "partial":
                target_status = "partial_collection"
                target_reason = latest_run["error_message"] or "The latest collection attempt was partial."
            elif not latest_snapshot:
                target_status = "successful_run_without_snapshot"
                target_reason = "Run history exists, but no snapshot timestamp is available."
                issue("successful_run_without_snapshot", target_reason, "warning", summary,
                      collection_run_id=latest_run["id"] if latest_run else None)
            else:
                target_status = "freshness_unavailable"
                target_reason = "A snapshot exists but its collection timestamp cannot be interpreted."
            summary["target_status"] = target_status
            summary["target_status_reason"] = target_reason
            data_time = _parse_snapshot_time(summary["latest_data_timestamp"])
            if data_time is not None and data_time < stale_collection_cutoff and not any(
                item["issue_type"] == "stale_restaurant"
                and str(item.get("platform") or "").casefold() == key[0]
                and _canonical_restaurant(str(item.get("restaurant") or "")).casefold() == key[1]
                and str(item.get("location") or "").casefold() == key[4]
                for item in issues
            ):
                issue("stale_restaurant", f"Latest linked snapshot data is older than {COLLECTION_STALE_DAYS} days despite collection-run history.",
                      "warning", summary, snapshot_id=summary["latest_snapshot_id"],
                      latest_data_timestamp=summary["latest_data_timestamp"])
            target_severity = (
                "error" if target_status in {"repeated_collection_failures", "parser_failure"}
                else "warning" if target_status in {"never_collected", "collection_failed", "partial_collection",
                                                    "empty_source_menu", "empty_menu_source_state_unknown",
                                                    "successful_but_stale", "successful_run_without_snapshot"}
                else None
            )
            if target_severity == "error":
                summary["health_status"] = "unhealthy"
            elif target_severity == "warning" and summary["health_status"] == "healthy":
                summary["health_status"] = "warning"

        stale_restaurants = [
            {
                "restaurant": summary["restaurant"], "platform": summary["platform"],
                "country": summary["country"], "city": summary["city"], "location": summary["location"],
                "latest_successful_collection": summary["latest_successful_collection"],
                "latest_data_timestamp": summary["latest_data_timestamp"],
            }
            for summary in by_identity_summaries.values()
            if (parsed := _parse_snapshot_time(summary["latest_data_timestamp"])) is not None
            and parsed < stale_collection_cutoff
        ]

        for summary in per_platform:
            relevant = [item for item in issues if str(item.get("platform") or "").casefold() == str(summary["platform"]).casefold()]
            platform_key = str(summary["platform"]).casefold()
            platform_target_summaries = [
                by_identity_summaries[key] for key in platform_groups[platform_key]
            ]
            if all(target["configuration_status"] != "executable" for target in platform_target_summaries):
                summary["health_status"] = "not_executable"
            else:
                summary["health_status"] = findings_status(relevant)
            status_counts: defaultdict[str, int] = defaultdict(int)
            for target in platform_target_summaries:
                status_counts[target["target_status"]] += 1
            summary["target_status_counts"] = dict(sorted(status_counts.items()))
        for summary in per_restaurant:
            relevant = [
                item for item in issues
                if _canonical_restaurant(str(item.get("restaurant") or "")).casefold() == _canonical_restaurant(summary["restaurant"]).casefold()
                and str(item.get("country") or "").casefold() == str(summary["country"]).casefold()
                and str(item.get("city") or "").casefold() == str(summary["city"]).casefold()
                and str(item.get("location") or "").casefold() == str(summary["location"] or "").casefold()
            ]
            summary["health_status"] = findings_status(relevant)

        aggregate_run_summary = aggregate(list(by_identity_summaries.values()), runs)

        error_count = sum(item["severity"] == "error" for item in issues)
        warning_count = sum(item["severity"] == "warning" for item in issues)
        status = "unhealthy" if error_count else "warning" if warning_count else "healthy"
        check_names = [
            "run_outcomes", "failure_streaks", "empty_successful_collections",
            "restaurant_freshness", "snapshot_freshness", "snapshot_item_count_drops",
            "configured_platform_coverage",
        ]
        target_status_counts: defaultdict[str, int] = defaultdict(int)
        for target in by_identity_summaries.values():
            target_status_counts[target["target_status"]] += 1
        return {
            "status": status,
            "total_runs": len(runs),
            "successful_runs": sum(value in {"success", "succeeded", "ok"} for value in all_statuses),
            "failed_runs": sum(value in {"failed", "error"} for value in all_statuses),
            "partial_runs": sum(value == "partial" for value in all_statuses),
            "success_rate": sum(value in {"success", "succeeded", "ok"} for value in all_statuses) / len(runs) if runs else None,
            "failure_rate": sum(value in {"failed", "error"} for value in all_statuses) / len(runs) if runs else None,
            "latest_successful_collection": aggregate_run_summary["latest_successful_collection"],
            "latest_successful_collection_source": aggregate_run_summary["latest_successful_collection_source"],
            "latest_failed_collection": aggregate_run_summary["latest_failed_collection"],
            "average_duration_seconds": aggregate_run_summary["average_duration_seconds"],
            "snapshots_produced": sum(run["snapshot_id"] is not None for run in runs),
            "items_produced": aggregate_run_summary["items_produced"],
            "stale_restaurants": stale_restaurants,
            "stale_restaurant_count": len(stale_restaurants),
            "stale_snapshots": [item for item in issues if item["issue_type"] == "stale_snapshot"],
            "stale_snapshot_count": sum(item["issue_type"] == "stale_snapshot" for item in issues),
            "per_platform": per_platform,
            "per_restaurant": per_restaurant,
            "per_target": list(by_identity_summaries.values()),
            "target_status_counts": dict(sorted(target_status_counts.items())),
            "configured_platform_coverage": list(coverage_by_target.values()),
            "item_count_drops": all_item_count_drops,
            "thresholds": {
                "stale_restaurant_days": COLLECTION_STALE_DAYS,
                "stale_snapshot_days": SNAPSHOT_STALE_DAYS,
                "repeated_failure_streak": COLLECTION_FAILURE_STREAK_THRESHOLD,
                "item_count_drop_ratio": 0.5,
                "item_count_baseline_minimum": 5,
            },
            "total_checks": len(check_names),
            "checks_run": check_names,
            "errors": error_count,
            "warnings": warning_count,
            "informational_findings": len(issues) - error_count - warning_count,
            "issues": issues,
        }
    finally:
        conn.close()


def record_checkout_feedback(
    *,
    platform: str,
    restaurant: str,
    location: str | None,
    cartly_known_total: float | None,
    actual_checkout_total: float | None,
    difference: float | None = None,
    difference_percentage: float | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    computed_difference = difference
    if computed_difference is None:
        if cartly_known_total is not None and actual_checkout_total is not None:
            computed_difference = float(actual_checkout_total) - float(cartly_known_total)
    computed_percentage = difference_percentage
    if computed_percentage is None and cartly_known_total not in (None, 0):
        if actual_checkout_total is not None and cartly_known_total is not None:
            computed_percentage = ((float(actual_checkout_total) - float(cartly_known_total)) / float(cartly_known_total)) * 100.0
    classification = _classify_checkout_feedback(
        cartly_known_total=cartly_known_total,
        actual_checkout_total=actual_checkout_total,
    )
    timestamp = _current_timestamp()
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO checkout_feedback (
            platform, restaurant, location, cartly_known_total, actual_checkout_total,
            difference, difference_percentage, classification, reason, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            platform,
            restaurant,
            location,
            cartly_known_total,
            actual_checkout_total,
            computed_difference,
            computed_percentage,
            classification,
            reason or "reported",
            timestamp,
        ),
    )
    row_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return {
        "id": row_id,
        "platform": platform,
        "restaurant": restaurant,
        "location": location,
        "cartly_known_total": cartly_known_total,
        "actual_checkout_total": actual_checkout_total,
        "difference": computed_difference,
        "difference_percentage": computed_percentage,
        "classification": classification,
        "reason": reason or "reported",
        "created_at": timestamp,
    }


def get_checkout_feedback_summary() -> dict[str, Any]:
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM checkout_feedback "
        "WHERE validation_source IS NULL OR validation_source != ? "
        "ORDER BY created_at DESC",
        (REAL_CHECKOUT_SOURCE,),
    ).fetchall()
    conn.close()
    if not rows:
        return {
            "status": "insufficient_feedback",
            "sample_count": 0,
            "exact_match_rate": None,
            "mean_absolute_difference": None,
            "median_absolute_difference": None,
            "percentage_within_aed_1": None,
            "percentage_within_5pct": None,
            "samples": [],
        }
    differences = [abs(float(row["difference"])) for row in rows if row["difference"] is not None]
    exact_count = sum(1 for row in rows if row["classification"] == "matched")
    within_one_aed = sum(1 for row in rows if row["difference"] is not None and abs(float(row["difference"])) <= 1.0)
    within_five_pct = sum(
        1
        for row in rows
        if row["difference_percentage"] is not None and abs(float(row["difference_percentage"])) <= 5.0
    )
    summary = {
        "status": "ok",
        "sample_count": len(rows),
        "exact_match_rate": exact_count / len(rows),
        "mean_absolute_difference": (sum(differences) / len(differences)) if differences else None,
        "median_absolute_difference": median(differences) if differences else None,
        "percentage_within_aed_1": (within_one_aed / len(rows)) * 100.0,
        "percentage_within_5pct": (within_five_pct / len(rows)) * 100.0,
        "samples": [dict(row) for row in rows],
    }
    return summary


REAL_CHECKOUT_SOURCE = "real_checkout"
CHECKOUT_VALIDATION_HIGH_CONFIDENCE_MINIMUM_SAMPLES = 5
SAVED_BASKET_MATERIAL_PRICE_CHANGE_PCT = 5.0


def _normalize_cost_components(values: dict[str, Any] | None) -> dict[str, float | None]:
    allowed = {"item_subtotal", "delivery_fee", "service_fee", "discount", "tax"}
    components: dict[str, float | None] = {}
    for name in sorted(allowed):
        value = (values or {}).get(name)
        numeric = _safe_float(value)
        components[name] = numeric if numeric is not None and numeric >= 0 else None
    return components


def _checkout_component_differences(
    cartly_components: dict[str, float | None],
    actual_components: dict[str, float | None],
) -> dict[str, dict[str, float]]:
    differences: dict[str, dict[str, float]] = {}
    for name in sorted(cartly_components):
        cartly_value = cartly_components[name]
        actual_value = actual_components[name]
        if cartly_value is None or actual_value is None:
            continue
        sign = -1 if name == "discount" else 1
        differences[name] = {
            "cartly_value": cartly_value,
            "actual_value": actual_value,
            "actual_minus_cartly_cost": (actual_value - cartly_value) * sign,
        }
    return differences


def record_checkout_validation(
    *, restaurant: str, country: str, city: str, location: str, platform: str,
    requested_items: list[dict[str, Any]], cartly_known_total: float | None,
    actual_checkout_total: float | None, checkout_timestamp: str,
    cartly_components: dict[str, Any] | None = None,
    actual_components: dict[str, Any] | None = None,
    cartly_comparison_complete: bool = True,
) -> dict[str, Any]:
    try:
        parsed_timestamp = datetime.fromisoformat(checkout_timestamp.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError("checkout_timestamp must be an ISO 8601 timestamp") from exc
    checkout_time = parsed_timestamp.isoformat()
    known_total = _safe_float(cartly_known_total)
    actual_total = _safe_float(actual_checkout_total)
    cartly_costs = _normalize_cost_components(cartly_components)
    actual_costs = _normalize_cost_components(actual_components)
    component_differences = _checkout_component_differences(cartly_costs, actual_costs)

    difference = absolute_difference = percentage_difference = None
    direction = "unknown"
    classification = "unable_to_validate"
    validation_reason = None
    if not cartly_comparison_complete:
        validation_reason = "cartly_comparison_incomplete"
    elif known_total is None or actual_total is None:
        validation_reason = "known_or_actual_total_missing_or_malformed"
    elif known_total <= 0 or actual_total <= 0:
        validation_reason = "known_or_actual_total_not_positive"
    else:
        difference = actual_total - known_total
        absolute_difference = abs(difference)
        percentage_difference = absolute_difference / actual_total * 100
        direction = "exact" if difference == 0 else "underestimated" if difference > 0 else "overestimated"
        if difference == 0:
            classification = "exact"
        elif percentage_difference <= 1:
            classification = "within_1_percent"
        elif percentage_difference <= 5:
            classification = "within_5_percent"
        else:
            classification = "over_5_percent"

    legacy_classification = _classify_checkout_feedback(
        cartly_known_total=known_total,
        actual_checkout_total=actual_total,
    )
    now = _current_timestamp()
    conn = connect_database()
    cursor = conn.cursor()
    cursor.execute(
        """INSERT INTO checkout_feedback (
               platform, restaurant, location, cartly_known_total, actual_checkout_total,
               difference, difference_percentage, classification, reason, created_at,
               country, city, requested_items_json, checkout_timestamp, validation_source,
               absolute_difference, absolute_percentage_difference, direction,
               validation_reason, validation_classification, cartly_components_json,
               actual_components_json, component_differences_json
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            platform, restaurant, location, known_total, actual_total, difference,
            ((actual_total - known_total) / known_total * 100)
            if known_total not in (None, 0) and actual_total is not None else None,
            legacy_classification, validation_reason or "real_checkout_validation", now,
            country, city, json.dumps(requested_items, ensure_ascii=False), checkout_time,
            REAL_CHECKOUT_SOURCE, absolute_difference, percentage_difference, direction,
            validation_reason, classification, json.dumps(cartly_costs, ensure_ascii=False),
            json.dumps(actual_costs, ensure_ascii=False), json.dumps(component_differences, ensure_ascii=False),
        ),
    )
    record_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return {
        "id": record_id,
        "validation_source": REAL_CHECKOUT_SOURCE,
        "restaurant": restaurant,
        "country": country,
        "city": city,
        "location": location,
        "platform": platform,
        "requested_items": requested_items,
        "cartly_known_total": known_total,
        "actual_checkout_total": actual_total,
        "difference": difference,
        "absolute_difference": absolute_difference,
        "percentage_difference": percentage_difference,
        "direction": direction,
        "classification": classification,
        "validation_reason": validation_reason,
        "component_differences": component_differences,
        "checkout_timestamp": checkout_time,
    }


def get_checkout_validation_summary(
    *, restaurant: str | None = None, country: str | None = None,
    city: str | None = None, location: str | None = None, platform: str | None = None,
) -> dict[str, Any]:
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    filters = ["validation_source = ?"]
    values: list[Any] = [REAL_CHECKOUT_SOURCE]
    for column, value in (("restaurant", restaurant), ("country", country), ("city", city),
                          ("location", location), ("platform", platform)):
        if value is not None:
            filters.append(f"LOWER(COALESCE({column}, '')) = LOWER(?)")
            values.append(value)
    rows = conn.execute(
        f"SELECT * FROM checkout_feedback WHERE {' AND '.join(filters)} ORDER BY checkout_timestamp, id",
        values,
    ).fetchall()
    conn.close()

    valid_rows = [row for row in rows if row["validation_classification"] != "unable_to_validate"]
    unable_count = len(rows) - len(valid_rows)

    def metrics_for(samples: list[sqlite3.Row]) -> dict[str, Any]:
        count = len(samples)
        if count == 0:
            return {
                "validated_basket_count": 0,
                "exact_match_rate": None,
                "within_1_percent_rate": None,
                "within_5_percent_rate": None,
                "average_absolute_error": None,
                "median_absolute_error": None,
            }
        absolute_errors = [float(row["absolute_difference"]) for row in samples]
        pcts = [float(row["absolute_percentage_difference"]) for row in samples
                if row["absolute_percentage_difference"] is not None]
        exact = sum(row["validation_classification"] == "exact" for row in samples)
        within_1 = sum(value <= 1 for value in pcts)
        within_5 = sum(value <= 5 for value in pcts)
        return {
            "validated_basket_count": count,
            "exact_match_rate": exact / count,
            "within_1_percent_rate": within_1 / count,
            "within_5_percent_rate": within_5 / count,
            "average_absolute_error": sum(absolute_errors) / count,
            "median_absolute_error": median(absolute_errors),
        }

    platform_metrics = []
    for platform_name in sorted({row["platform"] for row in valid_rows}):
        platform_samples = [row for row in valid_rows if row["platform"] == platform_name]
        platform_metrics.append({"platform": platform_name, **metrics_for(platform_samples)})
    result = {
        "status": "ok" if valid_rows else "no_real_checkout_validations_yet" if not rows else "no_validatable_checkout_samples",
        "message": "no real checkout validations yet" if not rows else None,
        "real_checkout_validation_count": len(rows),
        "unable_to_validate_count": unable_count,
        **metrics_for(valid_rows),
        "platform_accuracy": platform_metrics,
        "samples": [dict(row) for row in rows],
    }
    return result


def save_basket(
    *,
    basket_name: str,
    restaurant: str,
    country: str,
    city: str,
    location: str,
    items: list[dict[str, Any]],
    alert_threshold_pct: float | None = None,
    alert_direction: str = "lower",
) -> int:
    conn = connect_database()
    cursor = conn.cursor()
    timestamp = _current_timestamp()
    cursor.execute(
        """
        INSERT INTO saved_baskets (
            basket_name, restaurant, country, city, location, items_json, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            basket_name,
            restaurant,
            country,
            city,
            location,
            json.dumps(items, ensure_ascii=False),
            timestamp,
            timestamp,
        ),
    )
    basket_id = cursor.lastrowid
    if alert_threshold_pct is not None:
        cursor.execute(
            """
            INSERT INTO basket_alerts (basket_id, alert_threshold_pct, alert_direction, is_active, created_at, updated_at)
            VALUES (?, ?, ?, 1, ?, ?)
            """,
            (basket_id, alert_threshold_pct, alert_direction, timestamp, timestamp),
        )
    conn.commit()
    conn.close()
    return int(basket_id)


def get_saved_basket(*, basket_id: int) -> dict[str, Any] | None:
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT * FROM saved_baskets WHERE id = ?",
        (basket_id,),
    ).fetchone()
    if row is None:
        conn.close()
        return None
    alert_row = conn.execute(
        "SELECT * FROM basket_alerts WHERE basket_id = ? ORDER BY id DESC LIMIT 1",
        (basket_id,),
    ).fetchone()
    result = dict(row)
    result["items"] = json.loads(result["items_json"])
    last_comparison_json = result.pop("last_comparison_json", None)
    result["last_comparison"] = (
        json.loads(last_comparison_json) if last_comparison_json else None
    )
    if alert_row is not None:
        result["alert"] = dict(alert_row)
        result["alert_threshold_pct"] = alert_row["alert_threshold_pct"]
        result["alert_direction"] = alert_row["alert_direction"]
        result["alert_active"] = bool(alert_row["is_active"])
    else:
        result["alert"] = None
        result["alert_threshold_pct"] = None
        result["alert_direction"] = None
        result["alert_active"] = False
    conn.close()
    return result


def list_saved_baskets(
    *, restaurant: str | None = None, country: str | None = None,
    city: str | None = None, limit: int = 100,
) -> list[dict[str, Any]]:
    if limit <= 0:
        raise ValueError("limit must be positive")
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    where = []
    values: list[Any] = []
    if restaurant:
        where.append("restaurant = ?")
        values.append(restaurant)
    if country:
        where.append("country = ?")
        values.append(country)
    if city:
        where.append("city = ?")
        values.append(city)
    clause = f" WHERE {' AND '.join(where)}" if where else ""
    values.append(limit)
    rows = conn.execute(
        f"SELECT * FROM saved_baskets{clause} ORDER BY updated_at DESC LIMIT ?",
        values,
    ).fetchall()
    results = []
    for row in rows:
        item = dict(row)
        item["items"] = json.loads(item["items_json"])
        last_comparison_json = item.pop("last_comparison_json", None)
        item["last_comparison"] = (
            json.loads(last_comparison_json) if last_comparison_json else None
        )
        alert_row = conn.execute(
            "SELECT * FROM basket_alerts WHERE basket_id = ? ORDER BY id DESC LIMIT 1",
            (item["id"],),
        ).fetchone()
        if alert_row is not None:
            item["alert_threshold_pct"] = alert_row["alert_threshold_pct"]
            item["alert_direction"] = alert_row["alert_direction"]
            item["alert_active"] = bool(alert_row["is_active"])
        else:
            item["alert_threshold_pct"] = None
            item["alert_direction"] = None
            item["alert_active"] = False
        results.append(item)
    conn.close()
    return results


def update_basket(*, basket_id: int, **kwargs: Any) -> dict[str, Any]:
    conn = connect_database()
    cursor = conn.cursor()
    row = conn.execute("SELECT * FROM saved_baskets WHERE id = ?", (basket_id,)).fetchone()
    if row is None:
        conn.close()
        raise ValueError(f"Saved basket {basket_id} not found")
    timestamp = _current_timestamp()
    if "items" in kwargs:
        cursor.execute(
            "UPDATE saved_baskets SET items_json = ?, updated_at = ? WHERE id = ?",
            (json.dumps(kwargs["items"], ensure_ascii=False), timestamp, basket_id),
        )
    if "basket_name" in kwargs:
        cursor.execute("UPDATE saved_baskets SET basket_name = ?, updated_at = ? WHERE id = ?", (kwargs["basket_name"], timestamp, basket_id))
    if "restaurant" in kwargs:
        cursor.execute("UPDATE saved_baskets SET restaurant = ?, updated_at = ? WHERE id = ?", (kwargs["restaurant"], timestamp, basket_id))
    if "country" in kwargs:
        cursor.execute("UPDATE saved_baskets SET country = ?, updated_at = ? WHERE id = ?", (kwargs["country"], timestamp, basket_id))
    if "city" in kwargs:
        cursor.execute("UPDATE saved_baskets SET city = ?, updated_at = ? WHERE id = ?", (kwargs["city"], timestamp, basket_id))
    if "location" in kwargs:
        cursor.execute("UPDATE saved_baskets SET location = ?, updated_at = ? WHERE id = ?", (kwargs["location"], timestamp, basket_id))
    if "alert_threshold_pct" in kwargs or "alert_direction" in kwargs:
        threshold = kwargs.get("alert_threshold_pct")
        direction = kwargs.get("alert_direction", "lower")
        existing = conn.execute(
            "SELECT * FROM basket_alerts WHERE basket_id = ? ORDER BY id DESC LIMIT 1",
            (basket_id,),
        ).fetchone()
        values = (threshold, direction, 1, timestamp, timestamp)
        if existing is None:
            cursor.execute(
                "INSERT INTO basket_alerts (basket_id, alert_threshold_pct, alert_direction, is_active, created_at, updated_at) VALUES (?, ?, ?, 1, ?, ?)",
                (basket_id, threshold, direction, timestamp, timestamp),
            )
        else:
            cursor.execute(
                "UPDATE basket_alerts SET alert_threshold_pct = ?, alert_direction = ?, is_active = 1, updated_at = ? WHERE id = ?",
                (threshold if threshold is not None else existing["alert_threshold_pct"], direction, timestamp, existing["id"]),
            )
    conn.commit()
    result = get_saved_basket(basket_id=basket_id)
    conn.close()
    return result or {"id": basket_id, "updated": True}


def _saved_basket_item_signature(items: list[dict[str, Any]]) -> str:
    normalized_items = sorted(
        (
            normalize_item_name(str(item.get("name") or "")),
            int(item.get("quantity") or 0),
        )
        for item in items
    )
    return json.dumps(normalized_items, separators=(",", ":"))


def _money_changed(previous: Any, current: Any) -> bool:
    previous_value = _safe_float(previous)
    current_value = _safe_float(current)
    if previous_value is None or current_value is None:
        return previous_value != current_value
    return abs(previous_value - current_value) >= 0.01


def compare_saved_basket(*, basket_id: int) -> dict[str, Any]:
    basket = get_saved_basket(basket_id=basket_id)
    if basket is None:
        raise ValueError(f"Saved basket {basket_id} not found")

    current_result = compare_basket(
        restaurant=basket["restaurant"], country=basket["country"], city=basket["city"],
        location=basket["location"], items=basket["items"],
    )
    comparison_time = _current_timestamp()
    items_signature = _saved_basket_item_signature(basket["items"])
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    previous_row = conn.execute(
        "SELECT comparison_json, basket_items_json, compared_at FROM saved_basket_comparisons "
        "WHERE basket_id = ? ORDER BY id DESC LIMIT 1",
        (basket_id,),
    ).fetchone()
    previous_result = json.loads(previous_row["comparison_json"]) if previous_row else None
    previous_signature = previous_row["basket_items_json"] if previous_row else None
    changes: list[dict[str, Any]] = []

    if previous_result is not None:
        if previous_signature != items_signature:
            changes.append({"type": "basket_definition_changed"})
        else:
            previous_comparison = previous_result.get("comparison") or {}
            current_comparison = current_result.get("comparison") or {}
            if previous_comparison.get("cheapest_platform") != current_comparison.get("cheapest_platform"):
                changes.append({
                    "type": "cheapest_platform_changed",
                    "previous": previous_comparison.get("cheapest_platform"),
                    "current": current_comparison.get("cheapest_platform"),
                })

            previous_platforms = {row["platform"]: row for row in previous_result.get("platforms", [])}
            current_platforms = {row["platform"]: row for row in current_result.get("platforms", [])}
            for platform_name in sorted(previous_platforms.keys() | current_platforms.keys()):
                previous_platform = previous_platforms.get(platform_name, {})
                current_platform = current_platforms.get(platform_name, {})
                old_total = previous_platform.get("known_total")
                new_total = current_platform.get("known_total")
                if _money_changed(old_total, new_total):
                    changes.append({
                        "type": "known_total_changed", "platform": platform_name,
                        "previous": old_total, "current": new_total,
                    })

                previous_items = {
                    normalize_item_name(str(item.get("requested_name") or "")): item
                    for item in previous_platform.get("items", [])
                }
                current_items = {
                    normalize_item_name(str(item.get("requested_name") or "")): item
                    for item in current_platform.get("items", [])
                }
                for item_key in sorted(previous_items.keys() & current_items.keys()):
                    old_item = previous_items[item_key]
                    new_item = current_items[item_key]
                    old_available = bool(old_item.get("available"))
                    new_available = bool(new_item.get("available"))
                    if old_available != new_available:
                        changes.append({
                            "type": "item_became_unavailable" if old_available else "item_became_available",
                            "platform": platform_name,
                            "item": old_item.get("requested_name"),
                            "previous_available": old_available,
                            "current_available": new_available,
                        })
                    old_price = _safe_float(old_item.get("unit_price"))
                    new_price = _safe_float(new_item.get("unit_price"))
                    if old_available and new_available and old_price is not None and new_price is not None and old_price > 0:
                        difference_pct = abs(new_price - old_price) / old_price * 100
                        if difference_pct > SAVED_BASKET_MATERIAL_PRICE_CHANGE_PCT:
                            changes.append({
                                "type": "material_item_price_change", "platform": platform_name,
                                "item": old_item.get("requested_name"),
                                "previous_price": old_price, "current_price": new_price,
                                "difference_percentage": difference_pct,
                            })

            old_savings = previous_comparison.get("savings")
            new_savings = current_comparison.get("savings")
            if _money_changed(old_savings, new_savings):
                changes.append({"type": "savings_changed", "previous": old_savings, "current": new_savings})

    serialized_result = json.dumps(current_result, ensure_ascii=False, allow_nan=False)
    conn.execute(
        "INSERT INTO saved_basket_comparisons (basket_id, comparison_json, basket_items_json, compared_at) VALUES (?, ?, ?, ?)",
        (basket_id, serialized_result, items_signature, comparison_time),
    )
    conn.execute(
        "UPDATE saved_baskets SET last_comparison_json = ?, last_compared_at = ? WHERE id = ?",
        (serialized_result, comparison_time, basket_id),
    )
    conn.commit()
    conn.close()

    return {
        "status": "no_previous_comparison" if previous_result is None else "changed" if changes else "unchanged",
        "changed": bool(changes),
        "changes_detected": changes,
        "previous_result": previous_result,
        "current_result": current_result,
        "timestamp": comparison_time,
    }


def delete_basket(*, basket_id: int) -> dict[str, Any]:
    conn = connect_database()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM saved_basket_comparisons WHERE basket_id = ?", (basket_id,))
    cursor.execute("DELETE FROM basket_alerts WHERE basket_id = ?", (basket_id,))
    cursor.execute("DELETE FROM saved_baskets WHERE id = ?", (basket_id,))
    conn.commit()
    conn.close()
    return {"deleted": True, "basket_id": basket_id}


def validate_collection_data(data: dict[str, Any]) -> None:
    from collectors.pricing import is_valid_positive_price

    requested_items = data.get("items", [])
    if not isinstance(requested_items, list):
        raise ValueError("Collection items must be a list")
    for item in requested_items:
        if not isinstance(item, dict):
            raise ValueError("Collection contains a malformed requested item")
        if not isinstance(item.get("name"), str) or not item["name"].strip():
            raise ValueError("Collection contains a requested item without a name")
        price = item.get("price_aed")
        if price is not None and not is_valid_positive_price(price):
            name = str(item.get("name") or "(unnamed item)")
            raise ValueError(f"Collection contains an invalid requested-item price for {name}")

    menu_items = data.get("menu_items", [])
    if not isinstance(menu_items, list):
        raise ValueError("Collection menu_items must be a list")
    for item in menu_items:
        if not isinstance(item, dict):
            raise ValueError("Collection menu contains a malformed item")
        if not isinstance(item.get("name"), str) or not item["name"].strip():
            raise ValueError("Collection menu contains an item without a name")


def execute_collection_run(
    *,
    configuration: Any,
    continue_on_error: bool = True,
    failure_status: Callable[[Exception], str] | None = None,
) -> dict[str, Any]:
    from collectors import get_collector

    started = datetime.now(timezone.utc).isoformat()
    try:
        collector = get_collector(configuration.platform)
        result = collector.collect(
            platform=configuration.platform,
            country=configuration.country,
            city=configuration.city,
            restaurant=configuration.restaurant,
            location=configuration.location or "",
            url=configuration.url,
            items=list(configuration.items),
        )
        data = result.to_dict()
        data.update(
            platform=configuration.platform,
            country=configuration.country,
            city=configuration.city,
            restaurant=configuration.restaurant,
        )
        validate_collection_data(data)
        snapshot_id = save_data(data, location=configuration.location)
        quality = get_snapshot_collection_quality(snapshot_id)
        if quality is None:
            raise RuntimeError(f"Saved snapshot {snapshot_id} could not be read")
        if quality["valid_item_count"] == 0 and quality["rejected_item_count"] > 0:
            run_status = "failed"
            error_message = "Collection produced no valid menu items"
        elif quality["completeness_status"] == "partial":
            run_status = "partial"
            error_message = quality["completeness_reason"] or "Collection produced a partial menu"
        else:
            run_status = "success"
            error_message = None
        completed = datetime.now(timezone.utc).isoformat()
        duration = (datetime.now(timezone.utc) - datetime.fromisoformat(started.replace("Z", "+00:00"))).total_seconds()
        run = record_collection_run(
            platform=configuration.platform,
            country=configuration.country,
            city=configuration.city,
            restaurant=configuration.restaurant,
            location=configuration.location,
            started_at=started,
            completed_at=completed,
            duration_seconds=duration,
            status=run_status,
            snapshot_id=snapshot_id,
            items_collected=quality["valid_item_count"],
            error_message=error_message,
        )
        response = {
            "status": run_status,
            "snapshot_id": snapshot_id,
            "run": run,
            "configuration": configuration.model_dump() if hasattr(configuration, "model_dump") else vars(configuration),
        }
        if error_message:
            response["error"] = error_message
        return response
    except Exception as exc:
        completed = datetime.now(timezone.utc).isoformat()
        duration = (datetime.now(timezone.utc) - datetime.fromisoformat(started.replace("Z", "+00:00"))).total_seconds()
        status = failure_status(exc) if failure_status is not None else "failed"
        run = record_collection_run(
            platform=configuration.platform,
            country=configuration.country,
            city=configuration.city,
            restaurant=configuration.restaurant,
            location=configuration.location,
            started_at=started,
            completed_at=completed,
            duration_seconds=duration,
            status=status,
            snapshot_id=None,
            items_collected=0,
            error_message=str(exc),
        )
        if not continue_on_error:
            raise
        return {"status": status, "error": str(exc), "run": run, "configuration": configuration.model_dump() if hasattr(configuration, "model_dump") else vars(configuration)}


def collect_all_configurations(*, configurations: list[Any] | None = None, platform: str | None = None, country: str | None = None, city: str | None = None, restaurant: str | None = None, location: str | None = None) -> list[dict[str, Any]]:
    from configurations import get_executable_configurations

    if configurations is None:
        configurations = get_executable_configurations()
    filtered: list[Any] = []
    for configuration in configurations:
        if platform and configuration.platform.strip().lower() != platform.strip().lower():
            continue
        if country and configuration.country.strip().lower() != country.strip().lower():
            continue
        if city and configuration.city.strip().lower() != city.strip().lower():
            continue
        if restaurant and configuration.restaurant.strip().lower() != restaurant.strip().lower():
            continue
        if location and (configuration.location or "").strip().lower() != location.strip().lower():
            continue
        filtered.append(configuration)
    return [execute_collection_run(configuration=configuration, continue_on_error=True) for configuration in filtered]


def ensure_canonical_item(*, restaurant: str, canonical_name: str, category: str | None = None) -> dict[str, Any]:
    normalized_name = normalize_item_name(canonical_name)
    if not normalized_name:
        raise ValueError("canonical_name must not be empty")
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    existing = conn.execute(
        "SELECT * FROM canonical_items WHERE restaurant = ? AND normalized_name = ?",
        (restaurant, normalized_name),
    ).fetchone()
    if existing is not None:
        conn.close()
        return dict(existing)
    created_at = _current_timestamp()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO canonical_items (restaurant, canonical_name, normalized_name, category, created_at) VALUES (?, ?, ?, ?, ?)",
        (restaurant, canonical_name, normalized_name, category, created_at),
    )
    item_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return {
        "id": item_id,
        "restaurant": restaurant,
        "canonical_name": canonical_name,
        "normalized_name": normalized_name,
        "category": category,
        "created_at": created_at,
    }


def record_item_mapping(*, canonical_item_id: int, platform: str, platform_item_name: str, platform_item_name_normalized: str | None = None, match_method: str = "exact_normalized", confidence: float = 1.0, status: str = "confirmed") -> dict[str, Any]:
    normalized = normalize_item_name(platform_item_name) if platform_item_name_normalized is None else platform_item_name_normalized
    now = _current_timestamp()
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO item_mappings (
            canonical_item_id, platform, platform_item_name, normalized_name,
            match_method, confidence, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (canonical_item_id, platform, platform_item_name, normalized, match_method, confidence, status, now, now),
    )
    item_mapping_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return {
        "id": item_mapping_id,
        "canonical_item_id": canonical_item_id,
        "platform": platform,
        "platform_item_name": platform_item_name,
        "normalized_name": normalized,
        "match_method": match_method,
        "confidence": confidence,
        "status": status,
        "created_at": now,
        "updated_at": now,
    }


def record_fee_observation(*, snapshot_id: int | None, platform: str, restaurant: str, country: str | None = None, city: str | None = None, location: str | None = None, delivery_fee_aed: float | None = None, service_fee_aed: float | None = None, discount_aed: float | None = None, collected_at: str | None = None) -> dict[str, Any]:
    ts = collected_at or _current_timestamp()
    country = country or ""
    city = city or ""
    conn = connect_database()
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO fee_observations (
            snapshot_id, platform, country, city, restaurant, location,
            delivery_fee_aed, service_fee_aed, discount_aed, collected_at, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            snapshot_id,
            platform,
            country,
            city,
            restaurant,
            location,
            delivery_fee_aed,
            service_fee_aed,
            discount_aed,
            ts,
            _current_timestamp(),
        ),
    )
    row_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return {
        "id": row_id,
        "snapshot_id": snapshot_id,
        "platform": platform,
        "country": country,
        "city": city,
        "restaurant": restaurant,
        "location": location,
        "delivery_fee_aed": delivery_fee_aed,
        "service_fee_aed": service_fee_aed,
        "discount_aed": discount_aed,
        "collected_at": ts,
    }


def record_availability_observation(*, snapshot_id: int | None, platform: str, restaurant: str, country: str | None = None, city: str | None = None, item_name: str, location: str | None = None, category: str | None = None, available: bool | int | None = None, collected_at: str | None = None) -> dict[str, Any]:
    ts = collected_at or _current_timestamp()
    country = country or ""
    city = city or ""
    conn = connect_database()
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO availability_observations (
            snapshot_id, platform, country, city, restaurant, location,
            item_name, category, available, collected_at, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            snapshot_id,
            platform,
            country,
            city,
            restaurant,
            location,
            item_name,
            category,
            None if available is None else int(bool(available)),
            ts,
            _current_timestamp(),
        ),
    )
    row_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return {
        "id": row_id,
        "snapshot_id": snapshot_id,
        "platform": platform,
        "country": country,
        "city": city,
        "restaurant": restaurant,
        "location": location,
        "item_name": item_name,
        "category": category,
        "available": available,
        "collected_at": ts,
    }


def record_promotion_observation(*, snapshot_id: int | None, platform: str, restaurant: str, country: str | None = None, city: str | None = None, location: str | None = None, promotion_text: str | None = None, promotion_type: str | None = None, discount_aed: float | None = None, collected_at: str | None = None) -> dict[str, Any]:
    ts = collected_at or _current_timestamp()
    country = country or ""
    city = city or ""
    conn = connect_database()
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO promotions (
            snapshot_id, platform, country, city, restaurant, location,
            promotion_text, promotion_type, discount_aed, collected_at, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            snapshot_id,
            platform,
            country,
            city,
            restaurant,
            location,
            promotion_text,
            promotion_type,
            discount_aed,
            ts,
            _current_timestamp(),
        ),
    )
    row_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return {
        "id": row_id,
        "snapshot_id": snapshot_id,
        "platform": platform,
        "country": country,
        "city": city,
        "restaurant": restaurant,
        "location": location,
        "promotion_text": promotion_text,
        "promotion_type": promotion_type,
        "discount_aed": discount_aed,
        "collected_at": ts,
    }


def sync_canonical_items_from_snapshots(*, restaurant: str, country: str | None = None, city: str | None = None, location: str | None = None) -> dict[str, Any]:
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    filters = ["LOWER(s.restaurant) = LOWER(?)"]
    values: list[Any] = [restaurant]

    if country:
        filters.append("LOWER(s.country) = LOWER(?)")
        values.append(country)
    if city:
        filters.append("LOWER(s.city) = LOWER(?)")
        values.append(city)
    if location:
        filters.append("LOWER(COALESCE(s.location, '')) = LOWER(?)")
        values.append(location)

    rows = conn.execute(
        f"""
        SELECT DISTINCT m.item_name, m.category, s.platform, s.location, s.country, s.city
        FROM menu_items m
        JOIN restaurant_snapshots s ON s.id = m.snapshot_id
        WHERE {' AND '.join(filters)}
        ORDER BY m.item_name
        """,
        values,
    ).fetchall()

    groupings: dict[str, dict[str, set[str]]] = defaultdict(dict)
    for row in rows:
        normalized = normalize_item_name(row["item_name"])
        if not normalized:
            continue
        groupings.setdefault(normalized, {}).setdefault(row["platform"], set()).add(row["item_name"])

    canonical_items_created = 0
    mappings_created: list[dict[str, Any]] = []
    for normalized_name, platform_map in sorted(groupings.items()):
        canonical_name = next(iter(next(iter(platform_map.values()))))
        existing_canonical = conn.execute(
            "SELECT * FROM canonical_items WHERE restaurant = ? AND normalized_name = ?",
            (restaurant, normalized_name),
        ).fetchone()
        canonical = ensure_canonical_item(
            restaurant=restaurant,
            canonical_name=canonical_name,
            category=(next((row["category"] for row in rows if normalize_item_name(row["item_name"]) == normalized_name and row["category"]), None) if rows else None),
        )
        if existing_canonical is None:
            canonical_items_created += 1

        for platform, item_names in sorted(platform_map.items()):
            for item_name in sorted(item_names):
                existing_mapping = conn.execute(
                    """
                    SELECT id FROM item_mappings
                    WHERE canonical_item_id = ? AND platform = ? AND normalized_name = ?
                    """,
                    (canonical["id"], platform, normalized_name),
                ).fetchone()
                if existing_mapping is None:
                    mapping = record_item_mapping(
                        canonical_item_id=canonical["id"],
                        platform=platform,
                        platform_item_name=item_name,
                        platform_item_name_normalized=normalized_name,
                        match_method="exact_normalized",
                        confidence=1.0,
                        status="confirmed",
                    )
                    mappings_created.append(mapping)

    conn.close()
    return {
        "canonical_items_created": canonical_items_created,
        "mappings_created": mappings_created,
    }


def match_item_names(item_name: str, platform: str, restaurant: str) -> bool:
    normalized_name = normalize_item_name(item_name)
    if not normalized_name:
        return False
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        """
        SELECT COUNT(*) as matches
        FROM item_mappings m
        JOIN canonical_items c ON c.id = m.canonical_item_id
        WHERE c.restaurant = ?
          AND LOWER(m.platform) = LOWER(?)
          AND m.normalized_name = ?
          AND m.status IN ('confirmed', 'review')
        """,
        (restaurant, platform, normalized_name),
    ).fetchone()
    conn.close()
    return (row["matches"] if row else 0) > 0


def evaluate_item_mapping_results(*, true_positives: int = 0, false_positives: int = 0, false_negatives: int = 0) -> dict[str, float]:
    precision = 0.0 if (true_positives + false_positives) == 0 else true_positives / (true_positives + false_positives)
    recall = 0.0 if (true_positives + false_negatives) == 0 else true_positives / (true_positives + false_negatives)
    f1 = 0.0 if (precision + recall) == 0 else (2 * precision * recall) / (precision + recall)
    return {
        "true_positives": float(true_positives),
        "false_positives": float(false_positives),
        "false_negatives": float(false_negatives),
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def evaluate_labelled_item_pairs(pairs: list[dict[str, Any]]) -> dict[str, Any]:
    true_positives = false_positives = false_negatives = 0
    results: list[dict[str, Any]] = []
    required = ("restaurant", "location", "platform_a", "item_a", "platform_b", "item_b", "expected_match")
    for index, pair in enumerate(pairs):
        if not isinstance(pair, dict):
            raise ValueError(f"Pair {index} must be an object")
        missing = [key for key in required if key not in pair]
        if missing:
            raise ValueError(f"Pair {index} is missing required fields: {', '.join(missing)}")
        string_fields = ("restaurant", "location", "platform_a", "item_a", "platform_b", "item_b")
        if any(not isinstance(pair[field], str) or not pair[field].strip() for field in string_fields):
            raise ValueError(f"Pair {index} string fields must be non-empty")
        if not isinstance(pair["expected_match"], bool):
            raise ValueError(f"Pair {index} expected_match must be a boolean")
        context_matches = bool(pair["restaurant"].strip() and pair["location"].strip())
        predicted_match = (
            context_matches
            and bool(normalize_item_name(pair["item_a"]))
            and normalize_item_name(pair["item_a"]) == normalize_item_name(pair["item_b"])
        )
        expected_match = pair["expected_match"]
        if predicted_match and expected_match:
            true_positives += 1
        elif predicted_match:
            false_positives += 1
        elif expected_match:
            false_negatives += 1
        results.append({**pair, "predicted_match": predicted_match})

    metrics = evaluate_item_mapping_results(
        true_positives=true_positives,
        false_positives=false_positives,
        false_negatives=false_negatives,
    )
    return {
        "status": "ok" if pairs else "insufficient_data",
        "sample_count": len(pairs),
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "precision": metrics["precision"],
        "recall": metrics["recall"],
        "f1": metrics["f1"],
        "results": results,
    }


def generate_item_match_candidates(
    *, restaurant: str, country: str, city: str, location: str, limit: int = 200
) -> list[dict[str, Any]]:
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    mapping_rows = conn.execute(
        """
         SELECT m.platform, m.normalized_name, m.status, m.canonical_item_id,
             c.normalized_name AS canonical_normalized
        FROM item_mappings m JOIN canonical_items c ON c.id = m.canonical_item_id
        WHERE m.status IN ('confirmed', 'rejected')
        """
    ).fetchall()
    confirmed_mappings: dict[tuple[str, str], set[int]] = defaultdict(set)
    for row in mapping_rows:
        if row["status"] == "confirmed":
            confirmed_mappings[(row["platform"].casefold(), row["normalized_name"])].add(row["canonical_item_id"])
    rejected_pairs = {
        (row["platform"].casefold(), row["normalized_name"], row["canonical_normalized"])
        for row in mapping_rows if row["status"] == "rejected"
    }
    rows = conn.execute(
        """
        SELECT s.id AS snapshot_id, s.platform, m.item_name, m.price_aed,
               s.restaurant, s.country, s.city, s.location, s.collected_at
        FROM restaurant_snapshots s
        JOIN menu_items m ON m.snapshot_id = s.id
        WHERE LOWER(s.restaurant) = LOWER(?) AND LOWER(s.country) = LOWER(?)
          AND LOWER(s.city) = LOWER(?) AND LOWER(COALESCE(s.location, '')) = LOWER(?)
          AND NOT EXISTS (
              SELECT 1 FROM restaurant_snapshots newer
              WHERE LOWER(newer.restaurant) = LOWER(s.restaurant)
                AND LOWER(newer.country) = LOWER(s.country)
                AND LOWER(newer.city) = LOWER(s.city)
                AND LOWER(COALESCE(newer.location, '')) = LOWER(COALESCE(s.location, ''))
                AND LOWER(newer.platform) = LOWER(s.platform)
                AND (newer.collected_at > s.collected_at
                     OR (newer.collected_at = s.collected_at AND newer.id > s.id))
          )
        ORDER BY s.platform, m.item_name
        """,
        (restaurant, country, city, location),
    ).fetchall()
    conn.close()

    items_by_platform: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        items_by_platform[row["platform"]].append(dict(row))

    candidates: list[dict[str, Any]] = []
    platforms = sorted(items_by_platform)
    for platform_index, platform_a in enumerate(platforms):
        for platform_b in platforms[platform_index + 1:]:
            for item_a in items_by_platform[platform_a]:
                normalized_a = normalize_item_name(item_a["item_name"])
                tokens_a = set(normalized_a.split())
                if not tokens_a:
                    continue
                for item_b in items_by_platform[platform_b]:
                    normalized_b = normalize_item_name(item_b["item_name"])
                    tokens_b = set(normalized_b.split())
                    if not tokens_b:
                        continue
                    overlap = len(tokens_a & tokens_b) / len(tokens_a | tokens_b)
                    exact = normalized_a == normalized_b
                    if not exact and (min(len(tokens_a), len(tokens_b)) < 2 or overlap < 0.8):
                        continue

                    price_a = _safe_float(item_a["price_aed"])
                    price_b = _safe_float(item_b["price_aed"])
                    price_similarity = None
                    if price_a is not None and price_b is not None and max(price_a, price_b) > 0:
                        price_similarity = 1 - abs(price_a - price_b) / max(price_a, price_b)
                        if not exact and price_similarity < 0.8:
                            continue

                    if (platform_b.casefold(), normalized_b, normalized_a) in rejected_pairs:
                        continue
                    canonical_ids_a = confirmed_mappings[(platform_a.casefold(), normalized_a)]
                    canonical_ids_b = confirmed_mappings[(platform_b.casefold(), normalized_b)]
                    if canonical_ids_a & canonical_ids_b:
                        continue

                    candidates.append({
                        "status": "candidate",
                        "restaurant": restaurant,
                        "country": country,
                        "city": city,
                        "location": location,
                        "platform_a": platform_a,
                        "snapshot_a": item_a["snapshot_id"],
                        "item_a": item_a["item_name"],
                        "price_a": price_a,
                        "platform_b": platform_b,
                        "snapshot_b": item_b["snapshot_id"],
                        "item_b": item_b["item_name"],
                        "price_b": price_b,
                        "name_similarity": 1.0 if exact else overlap,
                        "price_similarity": price_similarity,
                    })
                    if len(candidates) >= limit:
                        return candidates
    return candidates


def review_item_match_candidate(
    *, restaurant: str, country: str, city: str, location: str,
    platform_a: str, item_a: str, platform_b: str, item_b: str,
    status: str,
) -> dict[str, Any]:
    if status not in {"confirmed", "rejected"}:
        raise ValueError("Candidate review status must be confirmed or rejected")
    candidates = generate_item_match_candidates(
        restaurant=restaurant, country=country, city=city, location=location
    )
    candidate_exists = any(
        candidate["platform_a"].casefold() == platform_a.casefold()
        and candidate["item_a"] == item_a
        and candidate["platform_b"].casefold() == platform_b.casefold()
        and candidate["item_b"] == item_b
        for candidate in candidates
    )
    if not candidate_exists:
        raise ValueError("The item pair is not a current candidate for this restaurant and location")

    normalized_a = normalize_item_name(item_a)
    normalized_b = normalize_item_name(item_b)
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    canonical_row = conn.execute(
        "SELECT id FROM canonical_items WHERE restaurant = ? AND normalized_name = ?",
        (restaurant, normalized_a),
    ).fetchone()
    canonical_id = canonical_row["id"] if canonical_row else None
    for platform, normalized_name in ((platform_a, normalized_a), (platform_b, normalized_b)):
        existing_ids = conn.execute(
            "SELECT canonical_item_id FROM item_mappings WHERE platform = ? AND normalized_name = ?",
            (platform, normalized_name),
        ).fetchall()
        if any(row["canonical_item_id"] != canonical_id for row in existing_ids):
            conn.close()
            raise ValueError("Review would conflict with an existing item mapping; no mapping was changed")
    conn.close()

    canonical = ensure_canonical_item(restaurant=restaurant, canonical_name=item_a)
    reviewed_platform = platform_b
    reviewed_item = item_b
    normalized = normalized_b
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    existing = conn.execute(
        "SELECT * FROM item_mappings WHERE platform = ? AND normalized_name = ?",
        (reviewed_platform, normalized),
    ).fetchall()
    conflicts = [row for row in existing if row["canonical_item_id"] != canonical["id"]]
    if conflicts:
        conn.close()
        raise ValueError("Review would conflict with an existing item mapping; no mapping was changed")

    if status == "rejected":
        if any(row["status"] == "confirmed" for row in existing):
            conn.close()
            raise ValueError("A confirmed mapping cannot be rejected through candidate review")
        if existing:
            conn.execute(
                "UPDATE item_mappings SET status = 'rejected', match_method = 'manual_review', confidence = 0, updated_at = ? WHERE id = ?",
                (_current_timestamp(), existing[0]["id"]),
            )
            mapping_id = existing[0]["id"]
        else:
            now = _current_timestamp()
            cursor = conn.execute(
                """INSERT INTO item_mappings (
                       canonical_item_id, platform, platform_item_name, normalized_name,
                       match_method, confidence, status, created_at, updated_at
                   ) VALUES (?, ?, ?, ?, 'manual_review', 0, 'rejected', ?, ?)""",
                (canonical["id"], reviewed_platform, reviewed_item, normalized, now, now),
            )
            mapping_id = cursor.lastrowid
    else:
        mapping_id = None
        for platform, item_name in ((platform_a, item_a), (platform_b, item_b)):
            item_normalized = normalize_item_name(item_name)
            existing_side = conn.execute(
                "SELECT * FROM item_mappings WHERE platform = ? AND normalized_name = ?",
                (platform, item_normalized),
            ).fetchall()
            side_conflicts = [row for row in existing_side if row["canonical_item_id"] != canonical["id"]]
            if side_conflicts:
                conn.close()
                raise ValueError("Review would conflict with an existing item mapping; no mapping was changed")
            confirmed = next((row for row in existing_side if row["status"] == "confirmed"), None)
            if confirmed:
                continue
            if existing_side:
                conn.execute(
                    "UPDATE item_mappings SET status = 'confirmed', match_method = 'manual_review', confidence = 1, updated_at = ? WHERE id = ?",
                    (_current_timestamp(), existing_side[0]["id"]),
                )
                mapping_id = existing_side[0]["id"]
            else:
                now = _current_timestamp()
                cursor = conn.execute(
                    """INSERT INTO item_mappings (
                           canonical_item_id, platform, platform_item_name, normalized_name,
                           match_method, confidence, status, created_at, updated_at
                       ) VALUES (?, ?, ?, ?, 'manual_review', 1, 'confirmed', ?, ?)""",
                    (canonical["id"], platform, item_name, item_normalized, now, now),
                )
                mapping_id = cursor.lastrowid
        if mapping_id is None:
            mapping_id = next((row["id"] for row in existing if row["status"] == "confirmed"), None)

    conn.commit()
    conn.close()
    return {"status": status, "mapping_id": mapping_id}


def save_data(data: dict[str, Any], *, location: str | None = None) -> int:
    conn = connect_database()

    cursor = conn.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")
    menu_items = data.get("menu_items", [])
    rejected_items: list[tuple[int, str | None, str, Any, str]] = []
    identified_items: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    items_to_save: list[tuple[int, dict[str, Any]]] = []
    for source_index, menu_item in enumerate(menu_items):
        platform_item_id = menu_item.get("platform_item_id")
        if platform_item_id is None or not str(platform_item_id).strip():
            price = menu_item.get("price_aed")
            if price is not None and _price_issue_reason(price) is not None:
                rejected_items.append((
                    source_index,
                    None,
                    str(menu_item.get("name") or ""),
                    price,
                    "invalid_price",
                ))
            else:
                items_to_save.append((source_index, dict(menu_item)))
        else:
            identified_items.setdefault(str(platform_item_id), []).append((source_index, menu_item))

    for platform_item_id, identified in identified_items.items():
        explicit_prices = {
            _menu_item_price_identity(menu_item.get("price_aed"))
            for _, menu_item in identified
            if menu_item.get("price_aed") is not None
        }
        if len(explicit_prices) > 1:
            rejected_items.extend(
                (
                    source_index,
                    platform_item_id,
                    str(menu_item.get("name") or ""),
                    menu_item.get("price_aed"),
                    "conflicting_price",
                )
                for source_index, menu_item in identified
            )
            continue
        invalid_prices = [
            (source_index, menu_item)
            for source_index, menu_item in identified
            if menu_item.get("price_aed") is not None
            and _price_issue_reason(menu_item.get("price_aed")) is not None
        ]
        if invalid_prices:
            rejected_items.extend(
                (
                    source_index,
                    platform_item_id,
                    str(menu_item.get("name") or ""),
                    menu_item.get("price_aed"),
                    "invalid_price",
                )
                for source_index, menu_item in invalid_prices
            )
            continue

        source_index, first_item = identified[0]
        labels: list[str] = []
        for _, menu_item in identified:
            label = str(menu_item.get("category") or "").strip()
            if label and label not in labels:
                labels.append(label)
        primary_category = next(
            (label for label in labels if not _is_promotional_menu_section(label)),
            None,
        )
        selected_item = dict(first_item)
        selected_item["category"] = primary_category
        if selected_item.get("price_aed") is None:
            selected_item["price_aed"] = next(
                (
                    menu_item.get("price_aed")
                    for _, menu_item in identified
                    if menu_item.get("price_aed") is not None
                ),
                None,
            )
        selected_item["_category_labels"] = labels
        items_to_save.append((source_index, selected_item))

    for source_index, menu_item in items_to_save:
        labels = list(menu_item.get("_category_labels") or [])
        if not labels:
            label = str(menu_item.get("category") or "").strip()
            if label:
                labels = [label]
        menu_item["_category_labels"] = labels
    items_to_save.sort(key=lambda entry: entry[0])

    restaurant_name = data["restaurant"]
    if restaurant_name.strip().lower() == "saravana bhavan":
        restaurant_name = "Saravanaa Bhavan"
    elif restaurant_name.strip().lower() == "nando's restaurant":
        restaurant_name = "Nando's"
    elif restaurant_name.strip().lower() == "zaatar w zeit, by robots":
        restaurant_name = "Zaatar w Zeit"
    elif restaurant_name.strip().lower() == "jazeel restaurant and cafe":
        restaurant_name = "Jazeel"

    snapshot_location = data["location"] if location is None else location
    current_ids = {
        str(menu_item["platform_item_id"])
        for _, menu_item in items_to_save
        if menu_item.get("platform_item_id") is not None
        and str(menu_item["platform_item_id"]).strip()
    }
    previous_snapshot_id = None
    previous_ids: set[str] = set()
    conn.row_factory = sqlite3.Row
    candidates = conn.execute(
        """
        SELECT id, restaurant, location
        FROM restaurant_snapshots
        WHERE LOWER(platform) = LOWER(?)
          AND LOWER(country) = LOWER(?)
          AND LOWER(city) = LOWER(?)
        ORDER BY id DESC
        """,
        (data["platform"], data["country"], data["city"]),
    ).fetchall()
    for candidate in candidates:
        if (
            _canonical_restaurant(candidate["restaurant"]).casefold()
            != _canonical_restaurant(restaurant_name).casefold()
            or _canonical_location(candidate["location"] or "").casefold()
            != _canonical_location(snapshot_location or "").casefold()
        ):
            continue
        has_menu_rows = cursor.execute(
            "SELECT 1 FROM menu_items WHERE snapshot_id = ? LIMIT 1",
            (candidate["id"],),
        ).fetchone()
        if has_menu_rows is None:
            continue
        previous_snapshot_id = candidate["id"]
        previous_ids = {
            str(row[0])
            for row in cursor.execute(
                """
                SELECT DISTINCT platform_item_id
                FROM menu_items
                WHERE snapshot_id = ?
                  AND platform_item_id IS NOT NULL
                  AND TRIM(platform_item_id) != ''
                """,
                (previous_snapshot_id,),
            ).fetchall()
        }
        break

    completeness_status = "unknown"
    name_retention_ratio = None
    completeness_reasons: list[str] = []
    if previous_snapshot_id is None:
        if current_ids:
            completeness_status = "complete"
            completeness_reasons.append("no_previous_non_empty_snapshot")
        else:
            completeness_reasons.append("no_platform_item_ids_for_comparison")
    elif not previous_ids:
        completeness_reasons.append("previous_snapshot_has_no_platform_item_ids")
    else:
        name_retention_ratio = len(current_ids & previous_ids) / len(previous_ids)
        completeness_status = (
            "partial" if name_retention_ratio < 0.8 else "complete"
        )
        if completeness_status == "partial":
            completeness_reasons.append("platform_item_id_retention_below_80_percent")
        else:
            completeness_reasons.append("platform_item_id_retention_at_least_80_percent")

    if rejected_items:
        completeness_status = "partial"
        invalid_count = sum(reason == "invalid_price" for *_, reason in rejected_items)
        conflict_count = sum(reason == "conflicting_price" for *_, reason in rejected_items)
        if invalid_count:
            completeness_reasons.append(f"rejected_invalid_prices:{invalid_count}")
        if conflict_count:
            completeness_reasons.append(f"rejected_conflicting_prices:{conflict_count}")

    completeness_reason = ";".join(completeness_reasons) or None
    menu_status = data.get("menu_status") or (
        "available" if data.get("menu_items") else
        "closed" if data.get("store_open") is False else
        "empty" if "menu_items" in data else
        "not_collected"
    )
    if completeness_status == "partial" and menu_status not in {"closed", "empty"}:
        menu_status = "collection_partial"

    insert_columns = (
        "platform, country, city, restaurant, location, rating, delivery_fee_aed, "
        "service_fee_aed, discount_aed, eta_minutes, collected_at, restaurant_status, "
        "busy_status, store_open, promotion_text, promotion_type, raw_status, menu_status, "
        "completeness_status, compared_to_snapshot_id, name_retention_ratio, completeness_reason"
    )
    values = (
        data["platform"],
        data["country"],
        data["city"],
        restaurant_name,
        snapshot_location,
        data["rating"],
        data["delivery_fee_aed"],
        data["service_fee_aed"],
        data["discount_aed"],
        data["eta_minutes"],
        data.get("collected_at") or data.get("collection_timestamp") or _current_timestamp(),
        data.get("restaurant_status") or data.get("store_status"),
        data.get("busy_status"),
        None if data.get("store_open") is None else int(bool(data.get("store_open"))),
        data.get("promotion_text") or data.get("promotion"),
        data.get("promotion_type"),
        data.get("raw_status"),
        menu_status,
        completeness_status,
        previous_snapshot_id,
        name_retention_ratio,
        completeness_reason,
    )
    cursor.execute(
        f"INSERT INTO restaurant_snapshots ({insert_columns}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        values,
    )

    snapshot_id = cursor.lastrowid
    if snapshot_id is None:
        conn.rollback()
        conn.close()
        raise RuntimeError("SQLite did not return a snapshot ID")

    for item in data["items"]:
        cursor.execute("""
            INSERT INTO item_prices (
                snapshot_id,
                item_name,
                price_aed
            )
            VALUES (?, ?, ?)
        """, (
            snapshot_id,
            item["name"],
            item["price_aed"],
        ))

    for source_index, menu_item in items_to_save:
        cursor.execute("""
            INSERT INTO menu_items (
                snapshot_id,
                item_name,
                price_aed,
                category,
                available,
                platform_item_id
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            snapshot_id,
            menu_item["name"],
            menu_item["price_aed"],
            menu_item.get("category"),
            None if menu_item.get("available") is None else int(menu_item["available"]),
            menu_item.get("platform_item_id"),
        ))
        menu_item_id = cursor.lastrowid
        if menu_item_id is None:
            conn.rollback()
            conn.close()
            raise RuntimeError("SQLite did not return a menu item ID")
        cursor.executemany(
            "INSERT OR IGNORE INTO menu_item_categories (menu_item_id, label) VALUES (?, ?)",
            [(menu_item_id, label) for label in menu_item["_category_labels"]],
        )

    for source_index, platform_item_id, name, raw_price, reason in rejected_items:
        cursor.execute(
            """
            INSERT INTO rejected_menu_items (
                snapshot_id, source_index, platform_item_id, name, raw_price, reason
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                snapshot_id,
                source_index,
                platform_item_id,
                name,
                None if raw_price is None else str(raw_price),
                reason,
            ),
        )

    observed_at = data.get("collected_at") or data.get("collection_timestamp") or _current_timestamp()
    cursor.execute(
        """
        INSERT INTO fee_observations (
            snapshot_id, platform, country, city, restaurant, location,
            delivery_fee_aed, service_fee_aed, discount_aed, collected_at, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            snapshot_id,
            data["platform"],
            data["country"],
            data["city"],
            restaurant_name,
            data["location"] if location is None else location,
            data.get("delivery_fee_aed"),
            data.get("service_fee_aed"),
            data.get("discount_aed"),
            observed_at,
            _current_timestamp(),
        ),
    )

    for menu_item in menu_items:
        cursor.execute(
            """
            INSERT INTO availability_observations (
                snapshot_id, platform, country, city, restaurant, location,
                item_name, category, available, collected_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                snapshot_id,
                data["platform"],
                data["country"],
                data["city"],
                restaurant_name,
                data["location"] if location is None else location,
                menu_item.get("name"),
                menu_item.get("category"),
                None if menu_item.get("available") is None else int(bool(menu_item.get("available"))),
                observed_at,
                _current_timestamp(),
            ),
        )

    if data.get("promotion_text") or data.get("promotion_type") or data.get("discount_aed") is not None:
        cursor.execute(
            """
            INSERT INTO promotions (
                snapshot_id, platform, country, city, restaurant, location,
                promotion_text, promotion_type, discount_aed, collected_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                snapshot_id,
                data["platform"],
                data["country"],
                data["city"],
                restaurant_name,
                data["location"] if location is None else location,
                data.get("promotion_text") or data.get("promotion"),
                data.get("promotion_type"),
                data.get("discount_aed"),
                observed_at,
                _current_timestamp(),
            ),
        )

    conn.commit()
    conn.close()

    print(f"Saved snapshot to database. ID: {snapshot_id}")
    return int(snapshot_id)


def get_snapshot_collection_quality(snapshot_id: int) -> dict[str, Any] | None:
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            """
            SELECT s.menu_status, s.completeness_status, s.completeness_reason,
                   (SELECT COUNT(*) FROM menu_items m WHERE m.snapshot_id = s.id) AS valid_item_count,
                   (SELECT COUNT(*) FROM rejected_menu_items r WHERE r.snapshot_id = s.id) AS rejected_item_count
            FROM restaurant_snapshots s
            WHERE s.id = ?
            """,
            (snapshot_id,),
        ).fetchone()
        return dict(row) if row is not None else None
    finally:
        conn.close()


def list_snapshots(
    *,
    platform: str | None = None,
    country: str | None = None,
    restaurant: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    conn = connect_database()
    conn.row_factory = sqlite3.Row

    filters = []
    values: list[Any] = []
    for column, value in (
        ("platform", platform),
        ("country", country),
        ("restaurant", restaurant),
    ):
        if value:
            filters.append(f"{column} = ?")
            values.append(value)

    where_clause = f"WHERE {' AND '.join(filters)}" if filters else ""
    query = f"""
        SELECT id, platform, country, city, restaurant, location, rating,
               delivery_fee_aed, service_fee_aed, discount_aed, eta_minutes,
               collected_at
        FROM restaurant_snapshots
        {where_clause}
        ORDER BY collected_at DESC
        LIMIT ?
    """
    values.append(limit)
    rows = conn.execute(query, values).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_snapshot(snapshot_id: int, *, item_limit: int = 1000) -> dict[str, Any] | None:
    if item_limit <= 0:
        raise ValueError("item_limit must be positive")
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    snapshot = conn.execute(
        "SELECT * FROM restaurant_snapshots WHERE id = ?",
        (snapshot_id,),
    ).fetchone()
    if snapshot is None:
        conn.close()
        return None

    result = dict(snapshot)
    total_item_count = conn.execute(
        "SELECT COUNT(*) FROM item_prices WHERE snapshot_id = ?",
        (snapshot_id,),
    ).fetchone()[0]
    result["items"] = [
        dict(row)
        for row in conn.execute(
            """
            SELECT item_name AS name, price_aed
            FROM item_prices
            WHERE snapshot_id = ?
            ORDER BY id
            LIMIT ?
            """,
            (snapshot_id, item_limit),
        ).fetchall()
    ]
    result["items_truncated"] = total_item_count > item_limit
    conn.close()
    return result


def compare_latest(
    *,
    restaurant: str,
    item: str,
    city: str | None = None,
    country: str | None = None,
    location: str | None = None,
) -> dict[str, Any]:
    if not country or not city or not location:
        return {
            "results": [],
            "cheapest_platform": None,
            "cheapest_price": None,
            "price_difference": None,
            "number_of_platforms_with_data": 0,
            "status": "market_and_location_required",
            "location": location,
        }

    from collectors.catalog import PLATFORM_CATALOG

    conn = connect_database()
    conn.row_factory = sqlite3.Row
    try:
        states = _latest_location_menu_states(
            conn, restaurant=restaurant, country=country, city=city, location=location,
        )
        rows = []
        platform_states = []
        target = _normalize_name(item)
        for platform in (entry.name for entry in PLATFORM_CATALOG if entry.implemented):
            state = states[platform]
            snapshot = state["snapshot"]
            menu = state["menu"] if state["status"] == "available" else {}
            match = menu.get(target)
            collected_at = state["collected_at"]
            freshness = get_snapshot_freshness(collected_at) if collected_at else {
                "age_minutes": None, "freshness_status": None,
                "freshness_label": None, "should_refresh": True,
            }
            current_availability = (
                "available" if match is not None
                else "item_unavailable_or_unlisted" if state["status"] == "available"
                else state["status"]
            )
            if current_availability not in {"available", "item_unavailable_or_unlisted"}:
                freshness["should_refresh"] = True
            platform_states.append({
                "platform": platform,
                "available": match is not None,
                "current_availability": current_availability,
                "latest_collection_status": state["latest_collection_status"],
                "snapshot_id": snapshot["id"] if snapshot is not None else None,
                "location": snapshot["location"] if snapshot is not None else None,
                "collected_at": collected_at,
                **freshness,
            })
            if match is not None:
                name, price = match
                rows.append({
                    "platform": platform,
                    "snapshot_id": snapshot["id"],
                    "location": snapshot["location"],
                    **freshness,
                    "item": name,
                    "price": float(price),
                    "rating": snapshot["rating"],
                    "delivery_fee": snapshot["delivery_fee_aed"],
                    "service_fee": snapshot["service_fee_aed"],
                    "discount": snapshot["discount_aed"],
                    "eta": snapshot["eta_minutes"],
                    "collected_at": snapshot["collected_at"],
                })
    finally:
        conn.close()

    rows.sort(key=lambda row: (row["price"], row["platform"]))
    prices = [row["price"] for row in rows]
    cheapest_price = min(prices) if prices else None
    return {
        "results": rows,
        "cheapest_platform": rows[0]["platform"] if rows else None,
        "cheapest_price": cheapest_price,
        "price_difference": (max(prices) - cheapest_price) if prices else None,
        "number_of_platforms_with_data": len(rows),
        "status": "ok" if rows else "current_item_unavailable",
        "location": location,
        "platform_states": platform_states,
    }


_ADDON_PATTERN = re.compile(
    r"\b(add[- ]?ons?|addons?|extras?|modifiers?|variants?|toppings?|dips?|sauces?|options?|choices?)\b",
    re.IGNORECASE,
)


def _normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


def _canonical_restaurant(name: str) -> str:
    if _normalize_name(name) == "saravana bhavan":
        return "Saravanaa Bhavan"
    return name.strip()


def _canonical_location(value: str) -> str:
    text = _normalize_name(value)
    if text.startswith("al "):
        return text[3:]
    return text


def _location_matches(stored: str | None, requested: str) -> bool:
    requested_canonical = _canonical_location(requested)
    if not stored or not requested_canonical:
        return False
    stored_locations = re.split(r"[,;|]", stored)
    return any(
        _canonical_location(location) == requested_canonical
        for location in stored_locations
    )


def _configuration_matches_record(configuration: Any, record: sqlite3.Row | dict[str, Any]) -> bool:
    record = dict(record)
    return bool(
        configuration.location
        and str(record.get("platform") or "").casefold() == configuration.platform.casefold()
        and str(record.get("country") or "").casefold() == configuration.country.casefold()
        and str(record.get("city") or "").casefold() == configuration.city.casefold()
        and _canonical_restaurant(str(record.get("restaurant") or "")).casefold()
        == _canonical_restaurant(configuration.restaurant).casefold()
        and _location_matches(record.get("location"), configuration.location)
    )


def _database_identity_records(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT platform, country, city, restaurant, location
        FROM restaurant_snapshots
        UNION
        SELECT platform, country, city, restaurant, location
        FROM collection_runs
        """
    ).fetchall()


def get_configured_locations() -> list[dict[str, str]]:
    from configurations import CONFIGURATION_CATALOG

    conn = connect_database()
    conn.row_factory = sqlite3.Row
    try:
        locations: dict[tuple[str, str, str], dict[str, str]] = {}
        for record in _database_identity_records(conn):
            if any(not str(record[key] or "").strip() for key in (
                "platform", "country", "city", "restaurant", "location",
            )):
                continue
            for configuration in CONFIGURATION_CATALOG:
                if not _configuration_matches_record(configuration, record):
                    continue
                key = (
                    configuration.country.casefold(),
                    configuration.city.casefold(),
                    _canonical_location(configuration.location or ""),
                )
                locations.setdefault(key, {
                    "country": configuration.country,
                    "city": configuration.city,
                    "location": configuration.location or "",
                })
        return sorted(
            locations.values(),
            key=lambda location: (location["country"].casefold(), location["city"].casefold(), location["location"].casefold()),
        )
    finally:
        conn.close()


def match_configured_locations(
    *, location: str, country: str | None = None, city: str | None = None,
) -> list[dict[str, str]]:
    requested = _canonical_location(location)
    return [
        candidate for candidate in get_configured_locations()
        if _canonical_location(candidate["location"]) == requested
        and (country is None or candidate["country"].casefold() == country.casefold())
        and (city is None or candidate["city"].casefold() == city.casefold())
    ]


def get_configured_restaurants(
    *, location: str, country: str, city: str,
) -> list[dict[str, str | None]]:
    from configurations import CONFIGURATION_CATALOG
    from collectors.catalog import PLATFORM_CATALOG
    from handoff_urls import validated_handoff_url

    implemented = {platform.name.casefold() for platform in PLATFORM_CATALOG if platform.implemented}
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    try:
        restaurants: dict[tuple[str, str, str, str, str], dict[str, str | None]] = {}
        for record in _database_identity_records(conn):
            if any(not str(record[key] or "").strip() for key in (
                "platform", "country", "city", "restaurant", "location",
            )):
                continue
            for configuration in CONFIGURATION_CATALOG:
                if not _configuration_matches_record(configuration, record):
                    continue
                if configuration.platform.casefold() not in implemented:
                    continue
                if configuration.country.casefold() != country.casefold():
                    continue
                if configuration.city.casefold() != city.casefold():
                    continue
                if not _location_matches(configuration.location, location):
                    continue
                identity = (
                    configuration.country.casefold(),
                    configuration.city.casefold(),
                    _canonical_location(configuration.location or ""),
                    _canonical_restaurant(configuration.restaurant).casefold(),
                    configuration.platform.casefold(),
                )
                restaurants.setdefault(identity, {
                    "restaurant": configuration.restaurant,
                    "restaurant_id": configuration.restaurant,
                    "platform": configuration.platform,
                    "location": configuration.location or "",
                    "country": configuration.country,
                    "city": configuration.city,
                    "handoff_url": validated_handoff_url(configuration.url, configuration.platform),
                })
        return sorted(
            restaurants.values(),
            key=lambda restaurant: (restaurant["restaurant"].casefold(), restaurant["platform"].casefold()),
        )
    finally:
        conn.close()


def get_configured_restaurant_platforms(
    *, restaurant: str, country: str, city: str, location: str,
) -> list[str]:
    from collectors.catalog import PLATFORM_CATALOG
    from configurations import CONFIGURATION_CATALOG

    implemented = {platform.name.casefold(): platform.name for platform in PLATFORM_CATALOG if platform.implemented}
    platforms = {
        implemented[configuration.platform.casefold()]
        for configuration in CONFIGURATION_CATALOG
        if configuration.location
        and _canonical_restaurant(configuration.restaurant).casefold() == _canonical_restaurant(restaurant).casefold()
        and configuration.country.casefold() == country.casefold()
        and configuration.city.casefold() == city.casefold()
        and _location_matches(configuration.location, location)
        and configuration.platform.casefold() in implemented
    }
    return sorted(platforms, key=str.casefold)


def get_current_menu(
    *, restaurant: str, country: str, city: str, location: str,
    platforms: list[str], query: str | None = None, limit: int = 50,
) -> list[dict[str, Any]]:
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    try:
        conn.create_function(
            "cartly_casefold_contains",
            2,
            lambda value, needle: int(
                str(needle or "").casefold() in str(value or "").casefold()
            ),
        )
        states = _latest_location_menu_states(
            conn, restaurant=restaurant, country=country, city=city, location=location,
        )
        results = []
        for platform in platforms:
            state = states.get(platform, {
                "snapshot": None, "menu": {}, "status": "no_data",
                "collected_at": None, "latest_collection_status": None,
            })
            snapshot = state["snapshot"]
            items: list[dict[str, Any]] = []
            invalid_item_count = (
                conn.execute(
                    "SELECT COUNT(*) FROM rejected_menu_items WHERE snapshot_id = ?",
                    (snapshot["id"],),
                ).fetchone()[0]
                if snapshot is not None else 0
            )
            items_truncated = False
            valid_rows: list[dict[str, Any]] = []
            status = state["status"]
            blocked_statuses = {
                "closed", "empty", "collection_failed",
            }
            if snapshot is not None and status not in blocked_statuses:
                rows = conn.execute(
                    """
                    WITH ranked_menu_items AS (
                        SELECT id, item_name, price_aed, category, available, platform_item_id,
                               ROW_NUMBER() OVER (
                                   PARTITION BY CASE
                                       WHEN platform_item_id IS NOT NULL
                                            AND TRIM(platform_item_id) != ''
                                       THEN 'id:' || TRIM(platform_item_id)
                                       ELSE 'row:' || id
                                   END
                                   ORDER BY id
                               ) AS duplicate_rank
                        FROM menu_items
                        WHERE snapshot_id = ?
                    )
                    SELECT id, item_name, price_aed, category, available, platform_item_id
                    FROM ranked_menu_items
                    WHERE duplicate_rank = 1
                      AND cartly_casefold_contains(item_name, ?) = 1
                    ORDER BY lower(item_name), id
                    LIMIT ?
                    """,
                    (snapshot["id"], query or "", limit + 1),
                ).fetchall()
                items_truncated = len(rows) > limit
                for row in rows:
                    name = str(row["item_name"] or "").strip()
                    if not name:
                        invalid_item_count += 1
                        continue
                    raw_price = row["price_aed"]
                    numeric_price = _safe_float(raw_price)
                    if raw_price is not None and (numeric_price is None or numeric_price <= 0):
                        invalid_item_count += 1
                        continue
                    availability = row["available"]
                    if availability not in (None, 0, 1):
                        availability = None
                    valid_rows.append({
                        "name": name,
                        "price": numeric_price,
                        "price_status": "unknown" if raw_price is None else "valid",
                        "available": None if availability is None else bool(availability),
                        "category": row["category"],
                        "platform_item_id": row["platform_item_id"],
                    })
                items = valid_rows[:limit]
                if items and status == "no_usable_items":
                    status = "available"
                elif not items and status == "no_usable_items" and invalid_item_count:
                    status = "invalid"
            checked_at = state["collected_at"]
            freshness = get_snapshot_freshness(checked_at) if checked_at else {
                "age_minutes": None, "freshness_status": None,
                "freshness_label": None, "should_refresh": True,
            }
            if status != "available":
                freshness["should_refresh"] = True
            results.append({
                "platform": platform,
                "restaurant": restaurant,
                "location": location,
                "status": status,
                "available": status == "available",
                "snapshot_id": snapshot["id"] if snapshot is not None else None,
                "checked_at": checked_at,
                **freshness,
                "items": items,
                "items_truncated": items_truncated or len(valid_rows) > limit,
                "invalid_item_count": invalid_item_count,
            })
        return results
    finally:
        conn.close()


def get_meta_summary() -> dict[str, Any]:
    locations = get_configured_locations()
    restaurant_platforms = get_configured_restaurants_for_summary()
    restaurants = {
        (
            row["country"].casefold(), row["city"].casefold(),
            _canonical_location(row["location"]),
            _canonical_restaurant(row["restaurant_id"]).casefold(),
        )
        for row in restaurant_platforms
    }
    platforms = sorted({row["platform"] for row in restaurant_platforms}, key=str.casefold)

    freshness_distribution = {category: 0 for category in ("fresh", "recent", "aging", "stale", "unknown")}
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    conn.create_function("cartly_location_matches", 2, _location_matches)
    try:
        for row in restaurant_platforms:
            states = _latest_location_menu_states(
                conn, restaurant=row["restaurant_id"], country=row["country"],
                city=row["city"], location=row["location"],
            )
            state = next(
                (value for name, value in states.items() if name.casefold() == row["platform"].casefold()),
                None,
            )
            snapshot = state["snapshot"] if state else None
            if snapshot is None:
                freshness_distribution["unknown"] += 1
                continue
            freshness = get_snapshot_freshness(snapshot["collected_at"])
            freshness_distribution[freshness["freshness_status"] or "unknown"] += 1

        successful_run = conn.execute(
            """
                        SELECT r.completed_at, r.started_at
                        FROM collection_runs r
                        JOIN restaurant_snapshots s ON s.id = r.snapshot_id
                        WHERE LOWER(r.status) = 'success'
                            AND LOWER(r.platform) = LOWER(s.platform)
                            AND LOWER(r.country) = LOWER(s.country)
                            AND LOWER(r.city) = LOWER(s.city)
                            AND CASE WHEN LOWER(r.restaurant) = 'saravana bhavan' THEN 'saravanaa bhavan' ELSE LOWER(r.restaurant) END
                                    = CASE WHEN LOWER(s.restaurant) = 'saravana bhavan' THEN 'saravanaa bhavan' ELSE LOWER(s.restaurant) END
                            AND cartly_location_matches(s.location, r.location) = 1
                        ORDER BY COALESCE(r.completed_at, r.started_at) DESC, r.id DESC
            LIMIT 1
            """
        ).fetchone()
    finally:
        conn.close()

    return {
        "locations": locations,
        "location_count": len(locations),
        "platforms": platforms,
        "platform_count": len(platforms),
        "restaurant_count": len(restaurants),
        "latest_successful_collection_at": (
            successful_run[0] or successful_run[1] if successful_run else None
        ),
        "freshness_distribution": freshness_distribution,
    }


def get_configured_restaurants_for_summary() -> list[dict[str, str]]:
    return [
        restaurant
        for location in get_configured_locations()
        for restaurant in get_configured_restaurants(
            location=location["location"], country=location["country"], city=location["city"],
        )
    ]


def _is_modifier_or_addon(name: str, category: str | None) -> bool:
    haystack = f"{name} {category or ''}"
    if _ADDON_PATTERN.search(haystack):
        return True
    normalized = _normalize_name(name)
    return normalized.startswith("add ") or normalized.startswith("extra ")


def _comparable_menu_items(
    conn: sqlite3.Connection,
    snapshot_id: int,
) -> dict[str, tuple[str, float]]:
    rows = conn.execute(
        """
        SELECT item_name, price_aed, category, available
        FROM menu_items
        WHERE snapshot_id = ?
        ORDER BY id
        """,
        (snapshot_id,),
    ).fetchall()
    if not rows:
        rows = conn.execute(
            """
            SELECT item_name, price_aed, NULL AS category, NULL AS available
            FROM item_prices
            WHERE snapshot_id = ?
            ORDER BY id
            """,
            (snapshot_id,),
        ).fetchall()

    items: dict[str, tuple[str, float]] = {}
    for row in rows:
        name = row["item_name"] or ""
        price = row["price_aed"]
        numeric_price = _safe_float(price)
        if not name or numeric_price is None or numeric_price <= 0:
            continue
        if row["available"] == 0:
            continue
        if _is_modifier_or_addon(name, row["category"]):
            continue
        key = _normalize_name(name)
        if key not in items:
            items[key] = (name, numeric_price)
    return items


def compare_menus(
    *,
    restaurant: str,
    country: str,
    city: str,
    location: str,
    limit: int = 200,
) -> dict[str, Any]:
    if limit <= 0:
        raise ValueError("limit must be positive")
    from collectors.catalog import PLATFORM_CATALOG

    conn = connect_database()
    conn.row_factory = sqlite3.Row
    platform_rows: list[dict[str, Any]] = []
    menus: dict[str, dict[str, tuple[str, float]]] = {}
    states = _latest_location_menu_states(
        conn, restaurant=restaurant, country=country, city=city, location=location,
    )
    for platform in (platform.name for platform in PLATFORM_CATALOG if platform.implemented):
        state = states[platform]
        snapshot = state["snapshot"]
        menu = (
            {
                key: (name, float(price))
                for key, (name, price) in state["menu"].items()
            }
            if snapshot is not None and state["status"] == "available"
            else {}
        )
        freshness = (
            get_snapshot_freshness(state["collected_at"])
            if state["collected_at"] else {"freshness_status": None, "should_refresh": True}
        )
        if not menu:
            freshness["should_refresh"] = True
        platform_rows.append({
            "platform": platform,
            "location": snapshot["location"] if snapshot is not None else None,
            "snapshot_id": snapshot["id"] if snapshot is not None else None,
            "collected_at": state["collected_at"],
            "item_count": len(menu),
            "available": bool(menu),
            "status": state["status"],
            "age_minutes": freshness.get("age_minutes"),
            "freshness_status": freshness["freshness_status"],
            "freshness_label": freshness.get("freshness_label"),
            "should_refresh": freshness["should_refresh"],
        })
        if menu:
            menus[platform] = menu
    conn.close()

    matched_items: list[dict[str, Any]] = []
    if len(menus) >= 2:
        shared_keys = set.intersection(*(set(menu) for menu in menus.values()))
        for key in sorted(shared_keys):
            display_name = next(iter(menus.values()))[key][0]
            prices = {
                platform: menus[platform][key][1]
                for platform in menus
            }
            cheapest_price = min(prices.values())
            cheapest_platforms = [
                platform
                for platform, price in prices.items()
                if price == cheapest_price
            ]
            matched_items.append({
                "name": display_name,
                "prices": prices,
                "cheapest_platform": cheapest_platforms[0],
                "cheapest_price": cheapest_price,
                "price_difference": max(prices.values()) - cheapest_price,
            })

    total_matched_item_count = len(matched_items)
    return {
        "restaurant": _canonical_restaurant(restaurant),
        "country": country,
        "city": city,
        "location": location,
        "platforms": platform_rows,
        "items": matched_items[:limit],
        "matched_item_count": total_matched_item_count,
        "items_truncated": total_matched_item_count > limit,
        "number_of_platforms_with_data": len(menus),
    }


def _basket_menu_items(
    conn: sqlite3.Connection,
    snapshot_id: int,
) -> dict[str, tuple[str, Decimal]]:
    rows = conn.execute(
        """
        SELECT item_name, price_aed, category, available
        FROM menu_items
        WHERE snapshot_id = ?
        ORDER BY id
        """,
        (snapshot_id,),
    ).fetchall()

    items: dict[str, tuple[str, Decimal]] = {}
    for row in rows:
        name = row["item_name"] or ""
        price = row["price_aed"]
        if not name or price is None or row["available"] == 0:
            continue
        try:
            numeric_price = float(price)
            decimal_price = Decimal(str(price))
        except (TypeError, ValueError, InvalidOperation):
            continue
        if not math.isfinite(numeric_price) or decimal_price <= 0:
            continue
        if _is_modifier_or_addon(name, row["category"]):
            continue
        key = _normalize_name(name)
        if key and key not in items:
            items[key] = (name, decimal_price)
    return items


def _known_amount(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        numeric_value = float(value)
        amount = Decimal(str(value))
    except (TypeError, ValueError, InvalidOperation):
        return None
    if not math.isfinite(numeric_value) or amount < 0:
        return None
    return amount


FRESHNESS_THRESHOLDS_MINUTES = {
    "fresh": 15,
    "recent": 60,
    "aging": 24 * 60,
}
DEFAULT_REFRESH_THRESHOLD_MINUTES = 24 * 60


def _snapshot_age_seconds(
    collected_at: str | None,
    *,
    now: datetime | None = None,
) -> float | None:
    if not collected_at:
        return None
    try:
        collected = datetime.fromisoformat(collected_at.replace("Z", "+00:00"))
        if collected.tzinfo is None:
            collected = collected.astimezone()
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            current = current.astimezone()
        age = (current.astimezone(timezone.utc) - collected.astimezone(timezone.utc)).total_seconds()
    except (TypeError, ValueError, OverflowError):
        return None
    return max(age, 0.0)


def _format_age(age_minutes: int) -> str:
    if age_minutes < 60:
        return f"{age_minutes} min ago"
    hours = age_minutes // 60
    if age_minutes < 24 * 60:
        return f"{hours} {'hr' if hours == 1 else 'hrs'} ago"
    days = age_minutes // (24 * 60)
    return f"{days} {'day' if days == 1 else 'days'} ago"


def get_snapshot_freshness(
    collected_at: str | None,
    *,
    now: datetime | None = None,
    refresh_threshold_minutes: int = DEFAULT_REFRESH_THRESHOLD_MINUTES,
) -> dict[str, Any]:
    """Return deterministic snapshot age, label, and refresh decision.

    Naive timestamps are interpreted in the host's local timezone, matching
    existing collector timestamps; offset-aware timestamps are normalized to UTC.
    """
    if refresh_threshold_minutes < 0:
        raise ValueError("refresh_threshold_minutes must be non-negative")
    age_seconds = _snapshot_age_seconds(collected_at, now=now)
    if age_seconds is None:
        return {
            "age_minutes": None,
            "freshness_status": "stale",
            "freshness_label": "Prices may be outdated — collection time unavailable",
            "should_refresh": True,
        }

    age_minutes = int(age_seconds // 60)
    if age_seconds < FRESHNESS_THRESHOLDS_MINUTES["fresh"] * 60:
        status = "fresh"
    elif age_seconds < FRESHNESS_THRESHOLDS_MINUTES["recent"] * 60:
        status = "recent"
    elif age_seconds <= FRESHNESS_THRESHOLDS_MINUTES["aging"] * 60:
        status = "aging"
    else:
        status = "stale"

    age_label = _format_age(age_minutes) if age_minutes else "just now"
    if status == "stale":
        label = f"Prices may be outdated — checked {age_label}"
    else:
        label = f"Prices checked {age_label}"
    return {
        "age_minutes": age_minutes,
        "freshness_status": status,
        "freshness_label": label,
        "should_refresh": should_refresh_snapshot(
            collected_at,
            refresh_after_minutes=refresh_threshold_minutes,
            now=now,
        ),
    }


def is_snapshot_fresh(
    collected_at: str | None,
    *,
    max_age_minutes: int = FRESHNESS_THRESHOLDS_MINUTES["fresh"],
    now: datetime | None = None,
) -> bool:
    """Return whether a snapshot is younger than a configurable age threshold."""
    if max_age_minutes < 0:
        raise ValueError("max_age_minutes must be non-negative")
    age_seconds = _snapshot_age_seconds(collected_at, now=now)
    return age_seconds is not None and age_seconds < max_age_minutes * 60


def should_refresh_snapshot(
    collected_at: str | None,
    *,
    refresh_after_minutes: int = DEFAULT_REFRESH_THRESHOLD_MINUTES,
    now: datetime | None = None,
) -> bool:
    """Return true when no timestamp exists or the refresh age is reached."""
    if refresh_after_minutes < 0:
        raise ValueError("refresh_after_minutes must be non-negative")
    age_seconds = _snapshot_age_seconds(collected_at, now=now)
    return age_seconds is None or age_seconds >= refresh_after_minutes * 60


def _platform_confidence(
    *,
    complete: bool,
    cost_values: dict[str, Decimal | None],
    freshness_status: str,
) -> str:
    if not complete or freshness_status == "stale":
        return "low"
    fee_fields_known = all(
        cost_values[field] is not None
        for field in ("delivery_fee", "service_fee", "discount")
    )
    if fee_fields_known and freshness_status == "fresh":
        return "high"
    if freshness_status in {"fresh", "recent", "aging"} and any(
        value is not None for value in cost_values.values()
    ):
        return "medium"
    return "low"


def _count_real_checkout_validations(
    conn: sqlite3.Connection, *, restaurant: str, country: str, city: str,
    location: str, platform: str,
) -> int:
    row = conn.execute(
        """SELECT COUNT(*) FROM checkout_feedback
           WHERE validation_source = ? AND validation_classification != 'unable_to_validate'
             AND LOWER(CASE WHEN LOWER(restaurant)='saravana bhavan'
                            THEN 'saravanaa bhavan' ELSE restaurant END) = LOWER(?)
             AND LOWER(COALESCE(country,'')) = LOWER(?)
             AND LOWER(COALESCE(city,'')) = LOWER(?)
             AND LOWER(COALESCE(location,'')) = LOWER(?)
             AND LOWER(platform) = LOWER(?)""",
        (REAL_CHECKOUT_SOURCE, _canonical_restaurant(restaurant), country, city, location, platform),
    ).fetchone()
    return int(row[0]) if row else 0


CARTLY_SCORE_WEIGHTS = {
    "price": 40,
    "completeness": 20,
    "freshness": 15,
    "rating": 10,
    "eta": 10,
    "fee_transparency": 5,
}
CARTLY_ETA_SCORE_CAP_MINUTES = 120
CARTLY_SCORE_BANDS = ((85, "excellent"), (70, "good"), (50, "fair"), (0, "low"))


def _parse_eta_minutes(value: str | None) -> float | None:
    if not value:
        return None
    numbers = re.findall(r"\d+(?:\.\d+)?", value)
    if not numbers:
        return None
    parsed = [float(number) for number in numbers]
    if not all(math.isfinite(number) for number in parsed):
        return None
    return sum(parsed) / len(parsed)


def calculate_cartly_scores(
    platforms: list[dict[str, Any]],
    *,
    comparison_basis: str | None,
) -> tuple[list[dict[str, Any]], str | None]:
    """Calculate deterministic platform scores from available snapshot signals.

    Missing component values stay null and do not earn their configured weight.
    Incomplete baskets receive no score and are ineligible for best-overall.
    """
    eligible = [platform for platform in platforms if platform.get("complete")]
    price_values: dict[str, Decimal] = {}
    if comparison_basis == "known_total":
        price_values = {
            platform["platform"]: platform["_known_total_decimal"]
            for platform in eligible
            if platform.get("_known_total_decimal") is not None
        }
    elif comparison_basis == "item_subtotal":
        price_values = {
            platform["platform"]: platform["_subtotal"]
            for platform in eligible
        }

    price_scores: dict[str, float] = {}
    if len(price_values) >= 2:
        lowest = min(price_values.values())
        highest = max(price_values.values())
        for platform, value in price_values.items():
            price_scores[platform] = (
                100.0 if highest == lowest else float((highest - value) / (highest - lowest) * 100)
            )

    freshness_scores = {"fresh": 100.0, "recent": 80.0, "aging": 50.0, "stale": 0.0}
    best_platform: dict[str, Any] | None = None
    for platform in platforms:
        complete = bool(platform.get("complete"))
        freshness_status = platform.get("freshness_status")
        rating = platform.get("_rating")
        if rating is not None:
            try:
                rating = float(rating)
                if not math.isfinite(rating) or not 0 <= rating <= 5:
                    rating = None
            except (TypeError, ValueError):
                rating = None
        eta_minutes = _parse_eta_minutes(platform.get("_eta_minutes"))
        known_fees = sum(
            platform.get(field) is not None
            for field in ("delivery_fee", "service_fee", "discount")
        )
        fee_transparency = known_fees / 3 * 100 if known_fees else None
        components: dict[str, float | None] = {
            "price": price_scores.get(platform["platform"]),
            "completeness": 100.0 if complete else 0.0,
            "freshness": freshness_scores.get(freshness_status),
            "rating": rating / 5 * 100 if rating is not None else None,
            "eta": max(0.0, 100 * (1 - eta_minutes / CARTLY_ETA_SCORE_CAP_MINUTES))
            if eta_minutes is not None else None,
            "fee_transparency": fee_transparency,
        }
        if complete:
            score = round(sum(
                CARTLY_SCORE_WEIGHTS[name] * value / 100
                for name, value in components.items()
                if value is not None
            ), 1)
            score_band = next(band for threshold, band in CARTLY_SCORE_BANDS if score >= threshold)
        else:
            score = None
            score_band = "ineligible" if platform.get("available") else "unavailable"

        reasons: list[str] = []
        if not platform.get("available"):
            reasons.append("No valid full-menu snapshot")
        elif not complete:
            reasons.append("Basket is incomplete")
        elif components["price"] is not None:
            best_price = min(price_values.values()) if price_values else None
            current_price = price_values.get(platform["platform"])
            if current_price == best_price:
                reasons.append("Lowest comparable basket cost")
        if complete and freshness_status == "fresh":
            reasons.append("Fresh pricing data")
        elif freshness_status == "stale":
            reasons.append("Pricing snapshot is stale")
        if rating is not None:
            reasons.append(f"Restaurant rating: {rating:.1f}/5")
        if eta_minutes is not None:
            reasons.append(f"Estimated delivery: {eta_minutes:g} min")
        if known_fees == 3:
            reasons.append("Delivery, service, and discount fields are known")
        elif known_fees:
            reasons.append("Some fee fields are unknown")

        coverage = sum(
            CARTLY_SCORE_WEIGHTS[name]
            for name, value in components.items()
            if value is not None
        )
        if not complete or freshness_status == "stale" or components["price"] is None:
            confidence = "low"
        elif (
            freshness_status == "fresh"
            and coverage == 100
            and known_fees == 3
            and rating is not None
            and eta_minutes is not None
        ):
            confidence = "high"
        elif freshness_status in {"fresh", "recent"} and coverage >= 60:
            confidence = "medium"
        else:
            confidence = "low"

        platform["cartly_score"] = score
        platform["score_band"] = score_band
        platform["component_scores"] = components
        platform["score_reasons"] = reasons
        platform["score_confidence"] = confidence
        if complete and score is not None and (
            best_platform is None
            or score > best_platform["cartly_score"]
            or (score == best_platform["cartly_score"] and platform["platform"] < best_platform["platform"])
        ):
            best_platform = platform

    return platforms, best_platform["platform"] if best_platform else None


def compare_basket(
    *,
    restaurant: str,
    country: str,
    city: str,
    location: str,
    items: list[dict[str, Any]],
) -> dict[str, Any]:
    from collectors.catalog import PLATFORM_CATALOG
    from fee_rules import cash_handling_fee, estimate_service_fee, service_fee_basis

    platforms = [platform.name for platform in PLATFORM_CATALOG if platform.implemented]
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    try:
        menu_states = _latest_location_menu_states(
            conn, restaurant=restaurant, country=country, city=city, location=location,
        )

        platform_results: list[dict[str, Any]] = []
        complete_results: list[dict[str, Any]] = []
        available_platform_count = 0
        requested_items = [
            {"name": item["name"], "quantity": item["quantity"]}
            for item in items
        ]

        for platform in platforms:
            menu_state = menu_states.get(platform, {
                "snapshot": None, "menu": {}, "status": "no_data",
                "collected_at": None, "latest_collection_status": None,
            })
            selected_snapshot = menu_state["snapshot"]
            menu = (
                menu_state["menu"]
                if menu_state["status"] in {"available", "collection_partial"}
                else {}
            )
            snapshot_is_partial = (
                selected_snapshot is not None
                and str(selected_snapshot["completeness_status"] or "").casefold() == "partial"
            )
            rejected_items_by_name: dict[str, str] = {}
            if selected_snapshot is not None:
                rejected_rows = conn.execute(
                    """
                    SELECT name, reason
                    FROM rejected_menu_items
                    WHERE snapshot_id = ?
                    ORDER BY source_index
                    """,
                    (selected_snapshot["id"],),
                ).fetchall()
                for rejected_row in rejected_rows:
                    rejected_key = _normalize_name(rejected_row["name"])
                    if rejected_key:
                        rejected_items_by_name.setdefault(
                            rejected_key, str(rejected_row["reason"] or "rejected_price"),
                        )

            matched_items: list[dict[str, Any]] = []
            missing_items: list[dict[str, Any]] = []
            basket_items: list[dict[str, Any]] = []
            subtotal = Decimal("0")
            if selected_snapshot is not None and menu:
                available_platform_count += 1

            for requested in requested_items:
                match = menu.get(_normalize_name(requested["name"]))
                if match is None:
                    missing_item = {
                        "requested_name": requested["name"],
                        "matched_name": None,
                        "quantity": requested["quantity"],
                        "unit_price": None,
                        "line_total": None,
                        "available": False,
                    }
                    requested_key = _normalize_name(requested["name"])
                    if requested_key in rejected_items_by_name:
                        missing_item["reason"] = "rejected_price"
                        missing_item["availability_note"] = "Price was rejected during collection"
                    elif snapshot_is_partial:
                        missing_item["reason"] = "not_found_in_incomplete_capture"
                        missing_item["availability_note"] = "Not found in an incomplete capture"
                    missing_items.append(missing_item)
                    basket_items.append(missing_item)
                    continue
                matched_name, unit_price = match
                line_total = unit_price * requested["quantity"]
                subtotal += line_total
                matched_item = {
                    "requested_name": requested["name"],
                    "matched_name": matched_name,
                    "quantity": requested["quantity"],
                    "unit_price": float(unit_price),
                    "line_total": float(line_total),
                    "available": True,
                }
                matched_items.append(matched_item)
                basket_items.append(matched_item)

            available = selected_snapshot is not None and bool(menu)
            complete = available and not missing_items
            delivery_fee = _known_amount(selected_snapshot["delivery_fee_aed"]) if available else None
            service_fee = _known_amount(selected_snapshot["service_fee_aed"]) if available else None
            discount = _known_amount(selected_snapshot["discount_aed"]) if available else None
            tax = None
            cost_values = {
                "delivery_fee": None,
                "service_fee": service_fee,
                "discount": discount,
                "tax": tax,
            }
            has_cost_adjustments = any(value is not None for value in cost_values.values())
            known_total = None
            if available and matched_items:
                known_total = subtotal
                known_total += cost_values["delivery_fee"] or Decimal("0")
                known_total += service_fee or Decimal("0")
                known_total += tax or Decimal("0")
                known_total -= discount or Decimal("0")

            if not available:
                total_status = None
            elif not complete:
                total_status = "partial"
            elif all(value is not None for value in cost_values.values()):
                total_status = "complete"
            elif has_cost_adjustments:
                total_status = "partial"
            else:
                total_status = "items_only"

            platform_status = "unavailable" if not available else "complete" if complete else "partial"
            collected_at = menu_state["collected_at"]
            freshness = (
                get_snapshot_freshness(collected_at)
                if collected_at
                else {
                    "age_minutes": None,
                    "freshness_status": None,
                    "freshness_label": None,
                    "should_refresh": True,
                }
            )
            if not available:
                freshness["should_refresh"] = True
            confidence = _platform_confidence(
                complete=complete,
                cost_values=cost_values,
                freshness_status=freshness["freshness_status"] or "stale",
            )
            if snapshot_is_partial:
                confidence = "low"
            unknown_cost_components = [name for name, value in cost_values.items() if value is None]
            estimated_service_fee = estimate_service_fee(
                platform,
                subtotal if available else None,
            )
            items_plus_service_fee_estimate = (
                float(
                    (subtotal + Decimal(str(estimated_service_fee))).quantize(
                        Decimal("0.01"),
                        rounding=ROUND_HALF_UP,
                    )
                )
                if complete and estimated_service_fee is not None
                else None
            )
            platform_cash_fee, cash_fee_note = cash_handling_fee(platform)
            validation_sample_count = _count_real_checkout_validations(
                conn, restaurant=restaurant, country=country, city=city,
                location=location, platform=platform,
            )
            confidence_reasons: list[str] = []
            if not complete:
                confidence_reasons.append("requested_basket_incomplete")
            if snapshot_is_partial:
                confidence_reasons.append("snapshot_partial_capture")
            if any(item.get("reason") == "rejected_price" for item in missing_items):
                confidence_reasons.append("requested_item_price_rejected")
            if freshness["freshness_status"] == "stale":
                confidence_reasons.append("snapshot_stale")
            elif freshness["freshness_status"] is None:
                confidence_reasons.append("snapshot_freshness_unavailable")
            missing_major_fees = [name for name in ("delivery_fee", "service_fee") if cost_values[name] is None]
            if missing_major_fees:
                confidence_reasons.append("unknown_major_fees:" + ",".join(missing_major_fees))
            if unknown_cost_components:
                confidence_reasons.append("unknown_cost_components:" + ",".join(unknown_cost_components))
            if validation_sample_count < CHECKOUT_VALIDATION_HIGH_CONFIDENCE_MINIMUM_SAMPLES:
                confidence_reasons.append("insufficient_real_checkout_validation_evidence")
            if (
                not complete or freshness["freshness_status"] in {None, "stale"}
                or missing_major_fees
                or validation_sample_count < CHECKOUT_VALIDATION_HIGH_CONFIDENCE_MINIMUM_SAMPLES
            ):
                trust_confidence = "LOW"
            elif freshness["freshness_status"] != "fresh" or unknown_cost_components:
                trust_confidence = "MEDIUM"
            else:
                trust_confidence = "HIGH"
            if snapshot_is_partial:
                trust_confidence = "LOW"

            platform_result = {
                "platform": platform,
                "available": available,
                "status": platform_status,
                "current_availability": menu_state["status"],
                "latest_collection_status": menu_state["latest_collection_status"],
                "snapshot_id": selected_snapshot["id"] if selected_snapshot is not None else None,
                "snapshot_location": selected_snapshot["location"] if selected_snapshot is not None else None,
                "collected_at": collected_at,
                **freshness,
                "items": basket_items,
                "matched_items": matched_items,
                "missing_items": missing_items,
                "item_subtotal": float(subtotal) if available else None,
                "delivery_fee": float(delivery_fee) if delivery_fee is not None else None,
                "delivery_fee_status": "address_dependent",
                "service_fee": float(service_fee) if service_fee is not None else None,
                "service_fee_estimate": estimated_service_fee,
                "service_fee_basis": service_fee_basis(platform),
                "items_plus_service_fee_estimate": items_plus_service_fee_estimate,
                "items_plus_service_fee_estimate_basis": (
                    "Item subtotal plus unverified service-fee estimate; "
                    "excludes delivery, tax, and cash handling fees."
                ),
                "cash_handling_fee": platform_cash_fee,
                "cash_handling_fee_note": cash_fee_note,
                "discount": float(discount) if discount is not None else None,
                "tax": None,
                "known_total": float(known_total) if known_total is not None else None,
                "estimated_total": None,
                "total_status": total_status,
                "complete": complete,
                "completeness_status": (
                    selected_snapshot["completeness_status"]
                    if selected_snapshot is not None else None
                ),
                "confidence": confidence,
                "trust_confidence_level": trust_confidence,
                "confidence_reasons": confidence_reasons,
                "unknown_cost_components": unknown_cost_components,
                "checkout_validation_evidence_exists": validation_sample_count > 0,
                "checkout_validation_sample_count": validation_sample_count,
                "_rating": selected_snapshot["rating"] if available else None,
                "_eta_minutes": selected_snapshot["eta_minutes"] if available else None,
                "_snapshot_is_partial": snapshot_is_partial,
                "_cost_coverage": frozenset(name for name, value in cost_values.items() if value is not None),
                "_subtotal": subtotal,
                "_known_total_decimal": known_total,
            }
            platform_results.append(platform_result)
            if complete:
                complete_results.append(platform_result)

        comparison_basis: str | None = None
        winner_reason: str | None = None
        winner_confidence = "low"
        comparable_results: list[tuple[dict[str, Any], Decimal]] = []
        savings = None
        savings_percentage = None
        cheapest_platform = None
        comparison_coverage: frozenset[str] = frozenset()
        if complete_results:
            coverages = {result["_cost_coverage"] for result in complete_results}
            if len(complete_results) >= 2 and len(coverages) == 1:
                comparison_coverage = next(iter(coverages))
            if len(complete_results) >= 2 and comparison_coverage:
                comparison_basis = "known_total"
                comparable_results = [
                    (result, result["_known_total_decimal"])
                    for result in complete_results
                    if result["_known_total_decimal"] is not None
                ]
            else:
                comparison_basis = "item_subtotal"
                comparable_results = [(result, result["_subtotal"]) for result in complete_results]

            comparable_results.sort(key=lambda result: (result[1], result[0]["platform"]))
            cheapest_platform = comparable_results[0][0]["platform"]
            if len(complete_results) >= 2:
                savings = float(comparable_results[-1][1] - comparable_results[0][1])
                highest_comparable_cost = comparable_results[-1][1]
                savings_percentage = (
                    float((highest_comparable_cost - comparable_results[0][1]) / highest_comparable_cost * Decimal("100"))
                    if highest_comparable_cost > 0 else 0.0
                )
                if comparable_results[-1][1] == comparable_results[0][1]:
                    winner_reason = "Equal basket cost"
                elif comparison_basis == "item_subtotal":
                    winner_reason = "Lower item subtotal"
                elif comparison_coverage == frozenset({"delivery_fee"}):
                    winner_reason = "Lower cost after delivery fee"
                elif comparison_coverage == frozenset({"discount"}):
                    winner_reason = "Lower cost after discount"
                else:
                    winner_reason = "Lower known basket cost"
            elif len(complete_results) == 1:
                comparison_coverage = complete_results[0]["_cost_coverage"]
                comparison_basis = "known_total" if comparison_coverage else "item_subtotal"
                winner_reason = "Only complete basket available"

            statuses = [result["freshness_status"] for result in complete_results]
            confidences = [result["confidence"] for result in complete_results]
            if (
                len(complete_results) >= 2
                and comparison_basis == "known_total"
                and statuses
                and all(status == "fresh" for status in statuses)
                and all(confidence == "high" for confidence in confidences)
            ):
                winner_confidence = "high"
            elif (
                len(complete_results) >= 2
                and comparison_basis == "known_total"
                and all(status in {"fresh", "recent", "aging"} for status in statuses)
                and all(confidence in {"high", "medium"} for confidence in confidences)
            ):
                winner_confidence = "medium"
            else:
                winner_confidence = "low"

        comparison = {
            "cheapest_platform": cheapest_platform,
            "savings": savings,
            "savings_percentage": savings_percentage,
            "comparison_basis": comparison_basis,
            "winner_reason": winner_reason,
            "winner_confidence": winner_confidence,
        }

        platform_results, best_overall_platform = calculate_cartly_scores(
            platform_results,
            comparison_basis=comparison_basis,
        )
        for result in platform_results:
            if result.pop("_snapshot_is_partial", False):
                result["score_confidence"] = "low"
                result["score_reasons"].append("Snapshot is marked partial")
        deal_points: dict[str, int] = {}
        for platform_result in platform_results:
            if not platform_result["complete"]:
                continue
            points = 0
            for item in platform_result["matched_items"]:
                deal = get_deal_intelligence(
                    restaurant=restaurant,
                    platform=platform_result["platform"],
                    country=country,
                    city=city,
                    location=location,
                    item=item["requested_name"],
                )
                deal_weight = {"great_deal": 2, "good_deal": 1}.get(deal["deal_status"], 0)
                points += deal_weight * item["quantity"]
            if points > 0:
                deal_points[platform_result["platform"]] = points
        best_deal_platform = (
            min(deal_points, key=lambda platform: (-deal_points[platform], platform))
            if deal_points else None
        )
        comparison["best_overall_platform"] = best_overall_platform
        comparison["best_deal_platform"] = best_deal_platform

        confidence_rank = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}
        all_baskets_complete = bool(platform_results) and all(
            result["available"] and result["complete"] for result in platform_results
        )
        platform_trust_levels = [result["trust_confidence_level"] for result in platform_results]
        overall_trust = min(platform_trust_levels, key=lambda level: confidence_rank[level]) if platform_trust_levels else "LOW"
        if not all_baskets_complete:
            overall_trust = "LOW"
        trust_reasons = sorted({
            reason for result in platform_results for reason in result["confidence_reasons"]
        })
        if not all_baskets_complete and "one_or_more_platform_baskets_incomplete" not in trust_reasons:
            trust_reasons.append("one_or_more_platform_baskets_incomplete")
        trust = {
            "confidence_level": overall_trust,
            "confidence_reasons": trust_reasons,
            "freshness_by_platform": {
                result["platform"]: result["freshness_status"] for result in platform_results
            },
            "unknown_cost_components_by_platform": {
                result["platform"]: result["unknown_cost_components"] for result in platform_results
            },
            "checkout_validation_evidence_exists": any(
                result["checkout_validation_evidence_exists"] for result in platform_results
            ),
            "checkout_validation_samples_by_platform": {
                result["platform"]: result["checkout_validation_sample_count"] for result in platform_results
            },
            "high_confidence_validation_minimum": CHECKOUT_VALIDATION_HIGH_CONFIDENCE_MINIMUM_SAMPLES,
        }

        public_platform_results = []
        for result in platform_results:
            public_platform_results.append({
                key: value
                for key, value in result.items()
                if not key.startswith("_")
            })

        return {
            "restaurant": _canonical_restaurant(restaurant),
            "country": country,
            "city": city,
            "location": location,
            "items": requested_items,
            "requested_items": requested_items,
            "platforms": public_platform_results,
            "comparison": comparison,
            "cheapest_platform": cheapest_platform,
            "savings": savings,
            "best_overall_platform": best_overall_platform,
            "best_deal_platform": best_deal_platform,
            "trust": trust,
            "available_platform_count": available_platform_count,
        }
    finally:
        conn.close()


def _menu_parity_inventory(
    conn: sqlite3.Connection,
    snapshot_id: int,
) -> tuple[dict[str, str], dict[str, str]]:
    rows = conn.execute(
        """
        SELECT item_name, price_aed, category, available
        FROM menu_items
        WHERE snapshot_id = ?
        ORDER BY id
        """,
        (snapshot_id,),
    ).fetchall()
    listed: dict[str, str] = {}
    available: dict[str, str] = {}
    for row in rows:
        name = row["item_name"] or ""
        price = row["price_aed"]
        if not name or price is None or row["available"] == 0:
            if not name or price is None:
                continue
        try:
            numeric_price = float(price)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(numeric_price) or numeric_price <= 0:
            continue
        if _is_modifier_or_addon(name, row["category"]):
            continue
        key = _normalize_name(name)
        if not key:
            continue
        listed.setdefault(key, name)
        if row["available"] != 0:
            available.setdefault(key, name)
    return listed, available


def compare_menu_parity(
    *,
    restaurant: str,
    country: str,
    city: str,
    location: str,
    unmatched_limit: int = 50,
) -> dict[str, Any]:
    """Compare usable priced menus; parity is shared / union * 100.

    Usable items require a positive finite price and are not marked unavailable.
    Availability rate is usable unique items divided by positive-priced listed
    unique items. Parity is menu overlap, not user-basket completeness.
    """
    from collectors.catalog import PLATFORM_CATALOG

    platforms = [platform.name for platform in PLATFORM_CATALOG if platform.implemented]
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    try:
        states = _latest_location_menu_states(
            conn, restaurant=restaurant, country=country, city=city, location=location,
        )
        selected: dict[str, dict[str, Any]] = {}
        for platform in platforms:
            state = states[platform]
            snapshot = state["snapshot"]
            listed, available = (
                _menu_parity_inventory(conn, snapshot["id"])
                if snapshot is not None and state["status"] not in {
                    "closed", "empty", "collection_failed", "collection_partial",
                }
                else ({}, {})
            )
            selected[platform] = {
                "snapshot": snapshot,
                "listed": listed,
                "available": available,
                "menu_available": bool(listed),
                "status": state["status"],
                "collected_at": state["collected_at"],
            }

        platform_results: list[dict[str, Any]] = []
        for platform in platforms:
            data = selected.get(platform)
            listed = data["listed"] if data else {}
            usable = data["available"]
            snapshot = data["snapshot"]
            collected_at = data["collected_at"] if data else None
            freshness = get_snapshot_freshness(collected_at) if collected_at else {
                "freshness_status": None,
                "should_refresh": True,
            }
            if not data or not data["menu_available"]:
                freshness["should_refresh"] = True
            platform_result = {
                "platform": platform,
                "available": bool(data and data["menu_available"]),
                "status": data["status"] if data else "no_data",
                "snapshot_id": snapshot["id"] if snapshot is not None else None,
                "location": snapshot["location"] if snapshot is not None else None,
                "collected_at": collected_at,
                "age_minutes": freshness.get("age_minutes"),
                "freshness_status": freshness["freshness_status"],
                "freshness_label": freshness.get("freshness_label"),
                "should_refresh": freshness["should_refresh"],
                "total_items": len(usable) if listed else None,
                "listed_items": len(listed) if snapshot is not None else None,
                "availability_rate": round(len(usable) / len(listed) * 100, 2) if listed else None,
            }
            platform_results.append(platform_result)

        valid_platform_count = sum(data["menu_available"] for data in selected.values())
        parity_result: dict[str, Any] = {
            "shared_items": None,
            "platform_a_only_count": None,
            "platform_b_only_count": None,
            "platform_a_only_items": [],
            "platform_b_only_items": [],
            "parity_score": None,
        }
        if valid_platform_count == 2:
            platform_a, platform_b = platforms[:2]
            items_a = selected[platform_a]["available"]
            items_b = selected[platform_b]["available"]
            keys_a = set(items_a)
            keys_b = set(items_b)
            shared = keys_a & keys_b
            only_a = sorted(keys_a - keys_b)
            only_b = sorted(keys_b - keys_a)
            union = keys_a | keys_b
            parity_result = {
                "shared_items": len(shared),
                "platform_a_only_count": len(only_a),
                "platform_b_only_count": len(only_b),
                "platform_a_only_items": [items_a[key] for key in only_a[:unmatched_limit]],
                "platform_b_only_items": [items_b[key] for key in only_b[:unmatched_limit]],
                "parity_score": round(len(shared) / len(union) * 100, 2) if union else None,
            }

        return {
            "restaurant": _canonical_restaurant(restaurant),
            "country": country,
            "city": city,
            "location": location,
            "status": "complete" if valid_platform_count == 2 else "partial",
            "platforms": platform_results,
            "platform_a": platforms[0] if platforms else None,
            "platform_b": platforms[1] if len(platforms) > 1 else None,
            "total_items_platform_a": platform_results[0]["total_items"] if platform_results else None,
            "total_items_platform_b": platform_results[1]["total_items"] if len(platform_results) > 1 else None,
            "availability_rate_a": platform_results[0]["availability_rate"] if platform_results else None,
            "availability_rate_b": platform_results[1]["availability_rate"] if len(platform_results) > 1 else None,
            **parity_result,
            "valid_platform_count": valid_platform_count,
        }
    finally:
        conn.close()


def _parse_snapshot_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.astimezone()
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def _latest_location_menu_states(
    conn: sqlite3.Connection,
    *,
    restaurant: str,
    country: str,
    city: str,
    location: str,
) -> dict[str, dict[str, Any]]:
    from collectors.catalog import PLATFORM_CATALOG

    platforms = [platform.name for platform in PLATFORM_CATALOG if platform.implemented]
    snapshots = conn.execute(
        """
        SELECT id, platform, country, city, restaurant, location, collected_at,
               rating, eta_minutes, delivery_fee_aed, service_fee_aed, discount_aed,
               store_open, menu_status, completeness_status
        FROM restaurant_snapshots
        WHERE CASE WHEN LOWER(restaurant) = 'saravana bhavan'
                   THEN 'saravanaa bhavan' ELSE LOWER(restaurant) END = LOWER(?)
            AND LOWER(country) = LOWER(?) AND LOWER(city) = LOWER(?)
        ORDER BY platform, collected_at DESC, id DESC
        """,
        (_canonical_restaurant(restaurant), country, city),
    ).fetchall()
    runs = conn.execute(
        """
        SELECT id, platform, location, started_at, completed_at, status, error_message, snapshot_id
        FROM collection_runs
        WHERE CASE WHEN LOWER(restaurant) = 'saravana bhavan'
                   THEN 'saravanaa bhavan' ELSE LOWER(restaurant) END = LOWER(?)
            AND LOWER(country) = LOWER(?) AND LOWER(city) = LOWER(?)
        ORDER BY COALESCE(completed_at, started_at) DESC, id DESC
        """,
        (_canonical_restaurant(restaurant), country, city),
    ).fetchall()

    states: dict[str, dict[str, Any]] = {}
    for platform in platforms:
        snapshot = next((row for row in snapshots
                         if row["platform"].strip().casefold() == platform.casefold()
                         and _location_matches(row["location"], location)), None)
        latest_run = next((row for row in runs
                           if row["platform"].strip().casefold() == platform.casefold()
                           and _location_matches(row["location"], location)), None)
        run_time_value = (
            latest_run["completed_at"] or latest_run["started_at"]
            if latest_run is not None else None
        )
        run_time = _parse_snapshot_time(run_time_value)
        snapshot_time = _parse_snapshot_time(snapshot["collected_at"]) if snapshot else None
        run_status = str(latest_run["status"] or "").casefold() if latest_run else None

        partial_snapshot_run = (
            run_status == "partial"
            and snapshot is not None
            and latest_run["snapshot_id"] == snapshot["id"]
            and str(snapshot["menu_status"] or "").casefold() == "collection_partial"
        )
        if run_status in {"failed", "error", "partial"} and not partial_snapshot_run and (
            snapshot is None
            or run_time is None
            or snapshot_time is None
            or run_time >= snapshot_time
        ):
            states[platform] = {
                "snapshot": None,
                "menu": {},
                "status": "collection_failed" if run_status != "partial" else "collection_partial",
                "collected_at": run_time_value,
                "latest_collection_status": run_status,
            }
            continue

        if snapshot is None or (
            latest_run is not None
            and run_status == "success"
            and latest_run["snapshot_id"] is None
            and run_time is not None
            and (snapshot_time is None or run_time >= snapshot_time)
        ):
            states[platform] = {
                "snapshot": None,
                "menu": {},
                "status": "no_data",
                "collected_at": run_time_value,
                "latest_collection_status": run_status,
            }
            continue

        menu = _basket_menu_items(conn, snapshot["id"])
        menu_status = str(snapshot["menu_status"] or "").casefold()
        if snapshot["store_open"] == 0 or menu_status in {"closed", "unavailable", "not_available"}:
            status = "closed"
        elif menu_status == "empty":
            status = "empty"
        elif menu_status == "collection_partial":
            status = "collection_partial"
        elif menu:
            status = "available"
        else:
            status = "no_usable_items"
        states[platform] = {
            "snapshot": snapshot,
            "menu": menu,
            "status": status,
            "collected_at": snapshot["collected_at"],
            "latest_collection_status": run_status,
        }
    return states


def get_menu_price_history(
    *,
    restaurant: str,
    platform: str,
    country: str,
    city: str,
    location: str,
    item: str,
    days: int = 30,
    limit: int = 200,
) -> dict[str, Any] | None:
    """Calculate exact-item statistics from valid full-menu snapshots only.

    Change and percentage compare the newest price with the arithmetic mean
    over the requested window. The history list is capped, while statistics use
    every qualifying snapshot in the window.
    """
    if days <= 0 or limit <= 0:
        raise ValueError("days and limit must be positive")
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    target = _normalize_name(item)
    if not target:
        return None

    conn = connect_database()
    conn.row_factory = sqlite3.Row
    try:
        snapshots = conn.execute(
            """
            SELECT id, platform, country, city, restaurant, location, collected_at
            FROM restaurant_snapshots
            WHERE LOWER(platform) = LOWER(?)
                AND CASE WHEN LOWER(restaurant) = 'saravana bhavan'
                         THEN 'saravanaa bhavan' ELSE LOWER(restaurant) END
                    = LOWER(?)
                AND LOWER(country) = LOWER(?)
                AND LOWER(city) = LOWER(?)
                AND NOT EXISTS (
                    SELECT 1 FROM collection_runs r
                    WHERE r.snapshot_id = restaurant_snapshots.id
                      AND LOWER(TRIM(r.status)) IN ('failed', 'error')
                )
            ORDER BY collected_at DESC, id DESC
            """,
            (platform, _canonical_restaurant(restaurant), country, city),
        ).fetchall()

        observations: list[dict[str, Any]] = []
        display_name = item.strip()
        for snapshot in snapshots:
            if not _location_matches(snapshot["location"], location):
                continue
            collected = _parse_snapshot_time(snapshot["collected_at"])
            if collected is None or collected < cutoff:
                continue
            menu = _basket_menu_items(conn, snapshot["id"])
            match = menu.get(target)
            if match is None:
                continue
            matched_name, price = match
            display_name = matched_name
            observations.append({
                "snapshot_id": snapshot["id"],
                "collected_at": snapshot["collected_at"],
                "price": price,
            })

        if not observations:
            return None
        observations.sort(key=lambda observation: (_parse_snapshot_time(observation["collected_at"]), observation["snapshot_id"]))
        prices = [observation["price"] for observation in observations]
        latest_historical_price = prices[-1]
        average = sum(prices, Decimal("0")) / len(prices)
        price_change = latest_historical_price - average
        percentage = price_change / average * Decimal("100") if average else None
        selected_history = observations[-limit:]
        latest_states = _latest_location_menu_states(
            conn, restaurant=restaurant, country=country, city=city, location=location,
        )
        latest_state = next(
            (state for name, state in latest_states.items() if name.casefold() == platform.casefold()),
            {"snapshot": None, "menu": {}, "status": "no_data", "collected_at": None},
        )
        latest_usable_snapshot = next(
            (
                snapshot for snapshot in get_latest_usable_snapshots(conn)
                if snapshot["platform"].casefold() == platform.casefold()
                and _canonical_restaurant(snapshot["restaurant"]).casefold()
                    == _canonical_restaurant(restaurant).casefold()
                and snapshot["country"].casefold() == country.casefold()
                and snapshot["city"].casefold() == city.casefold()
                and _location_matches(snapshot["location"], location)
            ),
            None,
        )
        latest_menu = (
            _basket_menu_items(conn, latest_usable_snapshot["id"])
            if (
                latest_state["snapshot"] is not None
                and latest_usable_snapshot is not None
                and latest_state["snapshot"]["id"] == latest_usable_snapshot["id"]
            )
            else {}
        )
        current_match = latest_menu.get(target)
        current_availability = (
            "available" if current_match is not None
            else "item_unavailable_or_unlisted" if latest_state["status"] == "available"
            else latest_state["status"]
        )
        freshness = (
            get_snapshot_freshness(latest_state["collected_at"])
            if latest_state["collected_at"] else {"freshness_status": None}
        )
        return {
            "item": display_name,
            "platform": platform,
            "location": location,
            "days": days,
            "current_price": float(current_match[1]) if current_match is not None else None,
            "current_availability": current_availability,
            "current_freshness_status": freshness["freshness_status"],
            "latest_historical_price": float(latest_historical_price),
            "average_price": float(average),
            "minimum_price": float(min(prices)),
            "maximum_price": float(max(prices)),
            "observation_count": len(observations),
            "price_change": float(price_change),
            "price_change_percentage": float(percentage) if percentage is not None else None,
            "history": [
                {
                    "snapshot_id": observation["snapshot_id"],
                    "collected_at": observation["collected_at"],
                    "price": float(observation["price"]),
                }
                for observation in selected_history
            ],
        }
    finally:
        conn.close()


DEAL_THRESHOLDS = {
    "minimum_observations": 3,
    "great_deal_below_average_pct": -10.0,
    "good_deal_below_average_pct": -5.0,
    "above_average_pct": 5.0,
    "high_confidence_observations": 10,
}

COMPETITIVE_PRICE_POSITION_THRESHOLD_PCT = 10.0


def get_deal_intelligence(
    *,
    restaurant: str,
    platform: str,
    country: str,
    city: str,
    location: str,
    item: str,
    days: int = 30,
) -> dict[str, Any]:
    """Classify a current price against real full-menu history only.

    Deal claims require at least the configured minimum observation count.
    Promotional discounts are not used in this historical-price classification.
    """
    history = get_menu_price_history(
        restaurant=restaurant,
        platform=platform,
        country=country,
        city=city,
        location=location,
        item=item,
        days=days,
        limit=1,
    )
    if history is None:
        return {
            "restaurant": _canonical_restaurant(restaurant),
            "item": item,
            "platform": platform,
            "location": location,
            "days": days,
            "current_price": None,
            "historical_average": None,
            "historical_minimum": None,
            "historical_maximum": None,
            "observation_count": 0,
            "difference_from_average": None,
            "difference_from_average_pct": None,
            "deal_status": "insufficient_history",
            "confidence": "low",
            "freshness_status": None,
        }

    if history["current_availability"] != "available":
        return {
            "restaurant": _canonical_restaurant(restaurant),
            "item": history["item"],
            "platform": platform,
            "location": location,
            "days": days,
            "current_price": None,
            "historical_average": history["average_price"],
            "historical_minimum": history["minimum_price"],
            "historical_maximum": history["maximum_price"],
            "observation_count": history["observation_count"],
            "difference_from_average": None,
            "difference_from_average_pct": None,
            "deal_status": "current_menu_unavailable",
            "confidence": "low",
            "freshness_status": history["current_freshness_status"],
            "freshness_label": None,
            "current_availability": history["current_availability"],
        }

    freshness = get_snapshot_freshness(history["history"][-1]["collected_at"])
    difference = history["price_change"]
    difference_pct = history["price_change_percentage"]
    count = history["observation_count"]
    if count < DEAL_THRESHOLDS["minimum_observations"]:
        status = "insufficient_history"
        confidence = "low"
    else:
        if difference_pct <= DEAL_THRESHOLDS["great_deal_below_average_pct"]:
            status = "great_deal"
        elif difference_pct <= DEAL_THRESHOLDS["good_deal_below_average_pct"]:
            status = "good_deal"
        elif difference_pct >= DEAL_THRESHOLDS["above_average_pct"]:
            status = "above_average"
        else:
            status = "normal"
        if freshness["freshness_status"] == "stale":
            confidence = "low"
        elif (
            count >= DEAL_THRESHOLDS["high_confidence_observations"]
            and freshness["freshness_status"] == "fresh"
        ):
            confidence = "high"
        else:
            confidence = "medium"
    return {
        "restaurant": _canonical_restaurant(restaurant),
        "item": history["item"],
        "platform": platform,
        "location": location,
        "days": days,
        "current_price": history["current_price"],
        "historical_average": history["average_price"],
        "historical_minimum": history["minimum_price"],
        "historical_maximum": history["maximum_price"],
        "observation_count": count,
        "difference_from_average": difference,
        "difference_from_average_pct": difference_pct,
        "deal_status": status,
        "confidence": confidence,
        "freshness_status": freshness["freshness_status"],
        "freshness_label": freshness["freshness_label"],
        "current_availability": history["current_availability"],
    }


def _latest_location_menus(
    conn: sqlite3.Connection,
    *,
    restaurant: str,
    country: str,
    city: str,
    location: str,
) -> dict[str, dict[str, Any]]:
    return {
        platform: {"snapshot": state["snapshot"], "menu": state["menu"]}
        for platform, state in _latest_location_menu_states(
            conn, restaurant=restaurant, country=country, city=city, location=location,
        ).items()
        if state["status"] == "available"
    }


def get_menu_intelligence(
    *,
    restaurant: str,
    country: str,
    city: str,
    location: str,
    limit: int = 50,
    significant_gap_pct: float = COMPETITIVE_PRICE_POSITION_THRESHOLD_PCT,
) -> dict[str, Any]:
    """Summarize observed menu overlap, availability, category, and price gaps."""
    if limit <= 0 or significant_gap_pct < 0:
        raise ValueError("limit must be positive and significant_gap_pct non-negative")
    parity = compare_menu_parity(
        restaurant=restaurant,
        country=country,
        city=city,
        location=location,
        unmatched_limit=limit,
    )

    conn = connect_database()
    conn.row_factory = sqlite3.Row
    try:
        selected = _latest_location_menus(
            conn,
            restaurant=restaurant,
            country=country,
            city=city,
            location=location,
        )
        platforms = list(selected)
        inventories: dict[str, tuple[dict[str, str], dict[str, str]]] = {}
        categories: dict[str, dict[str, int]] = {}
        for platform, data in selected.items():
            snapshot_id = data["snapshot"]["id"]
            inventories[platform] = _menu_parity_inventory(conn, snapshot_id)
            counts: dict[str, int] = {}
            rows = conn.execute(
                """
                SELECT m.id, m.item_name, m.platform_item_id, m.category, c.label
                FROM menu_items m
                LEFT JOIN menu_item_categories c ON c.menu_item_id = m.id
                WHERE m.snapshot_id = ?
                """,
                (snapshot_id,),
            ).fetchall()
            grouped_categories: dict[str, dict[str, set[str]]] = {}
            for row in rows:
                normalized_name = _normalize_name(row["item_name"] or "")
                if normalized_name not in data["menu"]:
                    continue
                item_key = _distinct_menu_item_key(
                    row["platform_item_id"], row["item_name"], row["id"],
                )
                entry = grouped_categories.setdefault(item_key, {"labels": set()})
                label = str(row["label"] or row["category"] or "").strip()
                if label and not _is_promotional_menu_section(label):
                    entry["labels"].add(label)
            for entry in grouped_categories.values():
                labels = entry["labels"] or {"Uncategorized"}
                for category in labels:
                    counts[category] = counts.get(category, 0) + 1
            categories[platform] = counts

        price_gaps: list[dict[str, Any]] = []
        exclusive: list[dict[str, Any]] = []
        opportunities: list[dict[str, Any]] = []
        category_comparison: list[dict[str, Any]] = []
        if len(platforms) == 2:
            platform_a, platform_b = platforms
            menu_a = selected[platform_a]["menu"]
            menu_b = selected[platform_b]["menu"]
            keys_a, keys_b = set(menu_a), set(menu_b)
            for key in sorted(keys_a & keys_b):
                name_a, price_a = menu_a[key]
                name_b, price_b = menu_b[key]
                low = min(price_a, price_b)
                high = max(price_a, price_b)
                difference = high - low
                difference_pct = float(difference / low * Decimal("100")) if low else 0.0
                lower_platform = platform_a if price_a <= price_b else platform_b
                if difference_pct < 5:
                    position_a = position_b = "similar"
                elif price_a == price_b:
                    position_a = position_b = "equal_lowest"
                elif price_a < price_b:
                    position_a = "significantly_cheaper" if difference_pct >= significant_gap_pct else "cheaper"
                    position_b = "significantly_more_expensive" if difference_pct >= significant_gap_pct else "more_expensive"
                else:
                    position_a = "significantly_more_expensive" if difference_pct >= significant_gap_pct else "more_expensive"
                    position_b = "significantly_cheaper" if difference_pct >= significant_gap_pct else "cheaper"
                price_gaps.append({
                    "item_name": name_a,
                    "platform_a": platform_a,
                    "price_a": float(price_a),
                    "platform_b": platform_b,
                    "price_b": float(price_b),
                    "lower_price_platform": lower_platform,
                    "difference": float(difference),
                    "difference_percentage": round(difference_pct, 2),
                    "position": "similar" if difference_pct < 5 else "significant_gap" if difference_pct >= significant_gap_pct else "moderate_gap",
                    "platform_a_position": position_a,
                    "platform_b_position": position_b,
                })
                if difference_pct >= significant_gap_pct:
                    opportunities.append({
                        "type": "large_cross_platform_price_gap",
                        "item_name": name_a,
                        "lower_price_platform": lower_platform,
                        "difference": float(difference),
                        "difference_percentage": round(difference_pct, 2),
                    })

            for key in sorted(keys_a - keys_b):
                reason = "unavailable_on_other_platform" if key in inventories[platform_b][0] else "not_listed_on_other_platform"
                name = menu_a[key]
                exclusive.append({
                    "item_name": name[0],
                    "available_on": platform_a,
                    "missing_from": platform_b,
                    "reason": reason,
                })
                opportunities.append({
                    "type": "platform_menu_coverage_gap",
                    "item_name": name[0],
                    "available_on": platform_a,
                    "missing_from": platform_b,
                    "reason": reason,
                })
            for key in sorted(keys_b - keys_a):
                reason = "unavailable_on_other_platform" if key in inventories[platform_a][0] else "not_listed_on_other_platform"
                name = menu_b[key]
                exclusive.append({
                    "item_name": name[0],
                    "available_on": platform_b,
                    "missing_from": platform_a,
                    "reason": reason,
                })
                opportunities.append({
                    "type": "platform_menu_coverage_gap",
                    "item_name": name[0],
                    "available_on": platform_b,
                    "missing_from": platform_a,
                    "reason": reason,
                })

            category_names = sorted(set(categories.get(platform_a, {})) | set(categories.get(platform_b, {})))
            category_comparison = [
                {
                    "category": category,
                    platform_a: categories.get(platform_a, {}).get(category, 0),
                    platform_b: categories.get(platform_b, {}).get(category, 0),
                }
                for category in category_names
            ]
            for category_row in category_comparison:
                count_a = category_row[platform_a]
                count_b = category_row[platform_b]
                largest = max(count_a, count_b)
                if largest >= 4 and abs(count_a - count_b) / largest >= 0.5:
                    opportunities.append({
                        "type": "category_coverage_difference",
                        "category": category_row["category"],
                        platform_a: count_a,
                        platform_b: count_b,
                    })

        freshness_statuses = [
            get_snapshot_freshness(data["snapshot"]["collected_at"])["freshness_status"]
            for data in selected.values()
        ]
        if len(selected) < 2 or any(status == "stale" for status in freshness_statuses):
            confidence = "low"
        elif all(status == "fresh" for status in freshness_statuses):
            confidence = "high"
        else:
            confidence = "medium"

        return {
            "restaurant": _canonical_restaurant(restaurant),
            "country": country,
            "city": city,
            "location": location,
            "platforms": parity["platforms"],
            "menu_parity": {
                "shared_items": parity["shared_items"],
                "platform_a_only_count": parity["platform_a_only_count"],
                "platform_b_only_count": parity["platform_b_only_count"],
                "parity_score": parity["parity_score"],
            },
            "price_gaps": sorted(price_gaps, key=lambda gap: (-gap["difference_percentage"], gap["item_name"]))[:limit],
            "platform_exclusive_items": exclusive[:limit],
            "category_comparison": category_comparison,
            "opportunities": opportunities[:limit],
            "confidence": confidence,
        }
    finally:
        conn.close()


def get_competitive_price(
    *,
    restaurant: str,
    country: str,
    city: str,
    location: str,
    item: str,
) -> dict[str, Any]:
    """Position an exact normalized item price across comparable platforms."""
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    try:
        states = _latest_location_menu_states(
            conn, restaurant=restaurant, country=country, city=city, location=location,
        )
    finally:
        conn.close()

    target = _normalize_name(item)
    platform_prices: list[dict[str, Any]] = []
    for platform, state in states.items():
        snapshot = state["snapshot"]
        match = state["menu"].get(target) if state["status"] == "available" else None
        collected_at = state["collected_at"]
        freshness = get_snapshot_freshness(collected_at) if collected_at else {
            "age_minutes": None, "freshness_status": None,
            "freshness_label": None, "should_refresh": True,
        }
        if match is None:
            freshness["should_refresh"] = True
        platform_prices.append({
            "platform": platform,
            "snapshot_id": snapshot["id"] if snapshot is not None else None,
            "location": snapshot["location"] if snapshot is not None else None,
            "collected_at": collected_at,
            **freshness,
            "available": match is not None,
            "current_availability": (
                "available" if match is not None
                else "item_unavailable_or_unlisted" if state["status"] == "available"
                else state["status"]
            ),
            "latest_collection_status": state["latest_collection_status"],
            "item_name": match[0] if match else None,
            "item_price": float(match[1]) if match else None,
        })

    comparable = [platform for platform in platform_prices if platform["available"]]
    prices = [platform["item_price"] for platform in comparable]
    has_alternatives = len(prices) >= 2
    lowest = min(prices) if has_alternatives else None
    average = sum(prices) / len(prices) if has_alternatives else None
    all_prices_equal = bool(prices) and all(price == prices[0] for price in prices)
    for platform in comparable:
        price = platform["item_price"]
        difference = price - lowest if lowest is not None else None
        difference_pct = difference / lowest * 100 if difference is not None and lowest else None
        if not has_alternatives:
            position = "uncompared"
        elif all_prices_equal:
            position = "equal_lowest"
        elif difference == 0:
            position = "lowest"
        elif average is not None and abs(price - average) / average * 100 <= 1:
            position = "at_average"
        elif average is not None and price < average:
            position = "below_average"
        else:
            position = "above_average"
        platform["difference_from_cheapest"] = difference
        platform["difference_from_cheapest_pct"] = difference_pct
        platform["relative_price_position"] = position

    winner = min(comparable, key=lambda platform: (platform["item_price"], platform["platform"])) if has_alternatives else None
    return {
        "restaurant": _canonical_restaurant(restaurant),
        "country": country,
        "city": city,
        "location": location,
        "item": item,
        "platforms": platform_prices,
        "comparable_platform_count": len(comparable),
        "cheapest_platform": winner["platform"] if winner else None,
        "market_average_price": average,
        "price_difference": max(prices) - lowest if has_alternatives and lowest is not None else None,
        "price_difference_percentage": (max(prices) - lowest) / max(prices) * 100 if has_alternatives and max(prices) else None,
        "comparison_basis": "item_price" if has_alternatives else None,
        "confidence": "high" if has_alternatives and all(p["freshness_status"] == "fresh" for p in comparable) else "medium" if has_alternatives else "low",
    }


def get_price_history(
    *,
    restaurant: str,
    item: str,
    country: str | None = None,
    city: str | None = None,
    location: str | None = None,
    platform: str | None = None,
    days: int = 30,
    limit: int = 200,
) -> list[dict[str, Any]]:
    if not country or not city or not location:
        return []
    if days <= 0 or limit <= 0:
        raise ValueError("days and limit must be positive")
    cutoff = (datetime.now() - timedelta(days=days)).isoformat()
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    conn.create_function("cartly_location_matches", 2, _location_matches)

    filters = [
        "CASE WHEN LOWER(s.restaurant) = 'saravana bhavan' "
        "THEN 'saravanaa bhavan' ELSE LOWER(s.restaurant) END = LOWER(?)",
        "LOWER(s.country) = LOWER(?)",
        "LOWER(s.city) = LOWER(?)",
        "cartly_location_matches(s.location, ?) = 1",
        "LOWER(p.item_name) = LOWER(?)",
        _valid_price_sql("p.price_aed"),
        "s.collected_at >= ?",
    ]
    values: list[Any] = [_canonical_restaurant(restaurant), country, city, location, item, cutoff]
    if platform:
        filters.append("LOWER(s.platform) = LOWER(?)")
        values.append(platform)
    values.append(limit)

    rows = conn.execute(
        f"""
         SELECT s.platform, p.item_name AS item, p.price_aed AS price,
             s.collected_at, s.location
        FROM restaurant_snapshots s
        JOIN item_prices p ON p.snapshot_id = s.id
        WHERE {' AND '.join(filters)}
        ORDER BY s.collected_at DESC, p.id DESC
        LIMIT ?
        """,
        values,
    ).fetchall()
    conn.close()
    return [
        {key: row[key] for key in ("platform", "item", "price", "collected_at")}
        for row in reversed(rows)
    ]


def get_analytics(*, limit: int = 500) -> dict[str, Any]:
    if limit <= 0:
        raise ValueError("limit must be positive")
    conn = connect_database()
    conn.row_factory = sqlite3.Row

    totals = conn.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM restaurant_snapshots) AS total_snapshots,
            (SELECT COUNT(DISTINCT platform) FROM restaurant_snapshots)
                AS total_platforms,
            (SELECT COUNT(DISTINCT restaurant) FROM restaurant_snapshots)
                AS total_restaurants,
            (SELECT COUNT(DISTINCT item_name) FROM item_prices
                WHERE {valid_price_sql}) AS total_tracked_items,
            (SELECT COUNT(*) FROM item_prices WHERE {valid_price_sql})
                AS number_of_price_observations
        """
    .format(valid_price_sql=_valid_price_sql("price_aed"))).fetchone()

    average_rows = conn.execute(
        f"""
            SELECT s.platform, AVG(p.price_aed) AS average_price,
                   COUNT(*) AS observation_count
            FROM restaurant_snapshots s
            JOIN item_prices p ON p.snapshot_id = s.id
            WHERE {_valid_price_sql("p.price_aed")}
            GROUP BY s.platform
            ORDER BY s.platform
            LIMIT ?
        """,
        (limit + 1,),
    ).fetchall()
    average_prices = [dict(row) for row in average_rows[:limit]]

    cheapest_rows = conn.execute(
        f"""
            WITH platform_prices AS (
                SELECT p.item_name AS item, s.platform,
                       AVG(p.price_aed) AS average_price,
                       COUNT(*) AS observation_count
                FROM restaurant_snapshots s
                JOIN item_prices p ON p.snapshot_id = s.id
                WHERE {_valid_price_sql("p.price_aed")}
                GROUP BY p.item_name, s.platform
            ), ranked AS (
                SELECT *, ROW_NUMBER() OVER (
                    PARTITION BY item ORDER BY average_price, platform
                ) AS row_number
                FROM platform_prices
            )
            SELECT item, platform, average_price, observation_count
            FROM ranked
            WHERE row_number = 1
            ORDER BY item
            LIMIT ?
        """,
        (limit + 1,),
    ).fetchall()
    cheapest_by_item = [dict(row) for row in cheapest_rows[:limit]]

    latest_snapshot_ids = [
        row["id"] for row in get_latest_usable_snapshots(conn)
    ]
    if latest_snapshot_ids:
        placeholders = ",".join("?" for _ in latest_snapshot_ids)
        price_change_rows = conn.execute(
            f"""
                WITH earliest_observations AS (
                    SELECT s.platform, p.item_name AS item, p.price_aed AS price,
                           s.collected_at,
                           ROW_NUMBER() OVER (
                               PARTITION BY s.platform, p.item_name
                               ORDER BY s.collected_at ASC, p.id ASC
                           ) AS first_row
                    FROM restaurant_snapshots s
                    JOIN item_prices p ON p.snapshot_id = s.id
                    WHERE {_valid_price_sql("p.price_aed")}
                ), latest_observations AS (
                    SELECT s.platform, p.item_name AS item, p.price_aed AS price,
                           s.collected_at,
                           ROW_NUMBER() OVER (
                               PARTITION BY s.platform, p.item_name
                               ORDER BY s.collected_at DESC, p.id DESC
                           ) AS last_row
                    FROM restaurant_snapshots s
                    JOIN item_prices p ON p.snapshot_id = s.id
                    WHERE {_valid_price_sql("p.price_aed")}
                      AND s.id IN ({placeholders})
                )
                SELECT first_obs.platform, first_obs.item,
                       first_obs.price AS earliest_price,
                       last_obs.price AS latest_price,
                       last_obs.price - first_obs.price AS price_change,
                       first_obs.collected_at AS earliest_collected_at,
                       last_obs.collected_at AS latest_collected_at
                FROM earliest_observations first_obs
                JOIN latest_observations last_obs
                  ON last_obs.platform = first_obs.platform
                 AND last_obs.item = first_obs.item
                WHERE first_obs.first_row = 1 AND last_obs.last_row = 1
                ORDER BY first_obs.item, first_obs.platform
                LIMIT ?
            """,
            (*latest_snapshot_ids, limit + 1),
        ).fetchall()
    else:
        price_change_rows = []
    price_changes = [dict(row) for row in price_change_rows[:limit]]
    conn.close()

    truncated_sections = [
        name
        for name, rows in (
            ("average_item_price_by_platform", average_rows),
            ("cheapest_platform_by_item", cheapest_rows),
            ("price_changes", price_change_rows),
        )
        if len(rows) > limit
    ]
    return {
        **dict(totals),
        "average_item_price_by_platform": average_prices,
        "cheapest_platform_by_item": cheapest_by_item,
        "price_changes": price_changes,
        "limit": limit,
        "truncated_sections": truncated_sections,
    }


def get_market_analysis(
    *,
    restaurant: str | None = None,
    platform: str | None = None,
    country: str | None = None,
    city: str | None = None,
    location: str | None = None,
    days: int = 30,
) -> dict[str, Any]:
    if days <= 0:
        raise ValueError("days must be positive")

    conn = connect_database()
    conn.row_factory = sqlite3.Row
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        where = []
        values: list[Any] = []
        if restaurant:
            where.append("CASE WHEN LOWER(restaurant) = 'saravana bhavan' THEN 'saravanaa bhavan' ELSE LOWER(restaurant) END = LOWER(?)")
            values.append(restaurant)
        if platform:
            where.append("LOWER(platform) = LOWER(?)")
            values.append(platform)
        if country:
            where.append("LOWER(country) = LOWER(?)")
            values.append(country)
        if city:
            where.append("LOWER(city) = LOWER(?)")
            values.append(city)
        if location:
            where.append("LOWER(location) = LOWER(?)")
            values.append(location)
        where_clause = " AND ".join(where)
        query = "SELECT * FROM restaurant_snapshots"
        if where_clause:
            query += f" WHERE {where_clause}"
        if where_clause:
            query += " AND collected_at >= ?"
        else:
            query += " WHERE collected_at >= ?"
        query += " ORDER BY collected_at DESC, id DESC"
        snapshots = conn.execute(query, values + [cutoff]).fetchall()

        if not snapshots:
            return {
                "status": "insufficient_data",
                "data_scope": {
                    "restaurant": restaurant,
                    "platform": platform,
                    "country": country,
                    "city": city,
                    "location": location,
                    "days": days,
                    "observation_count": 0,
                    "comparable_item_count": 0,
                    "date_range": None,
                    "platforms_included": [],
                    "locations_included": [],
                },
                "price_difference": {"comparison_count": 0, "median_pct": None, "mean_pct": None, "p75": None, "p90": None, "items_gt_5_pct": None, "items_gt_10_pct": None, "items_gt_20_pct": None},
                "fee_difference": {"delivery_fee_diff": None, "service_fee_diff": None, "total_known_cost_diff": None, "basis": "insufficient_data"},
                "winner_frequency": {},
                "winner_stability": {"observations": 0, "winner_changes": 0, "stability_percentage": None},
                "limitations": ["No qualifying historical snapshots were available within the requested window."],
            }

        by_platform: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for snapshot in snapshots:
            by_platform[snapshot["platform"]].append(dict(snapshot))

        comparable_values: list[float] = []
        comparisons: list[dict[str, Any]] = []
        for snapshot in snapshots:
            menu = _basket_menu_items(conn, snapshot["id"])
            if not menu:
                continue
            for other in snapshots:
                if other["id"] <= snapshot["id"]:
                    continue
                if snapshot["platform"] == other["platform"]:
                    continue
                if snapshot["location"] != other["location"] and not _location_matches(snapshot["location"], other["location"] or ""):
                    continue
                menu_other = _basket_menu_items(conn, other["id"])
                for item_key, (_, price_a) in menu.items():
                    price_b = menu_other.get(item_key)
                    if price_b is None:
                        continue
                    _, other_price = price_b
                    if price_a is None or other_price is None:
                        continue
                    denom = max(float(price_a), float(other_price))
                    if denom <= 0:
                        continue
                    percent = abs(float(price_a) - float(other_price)) / denom * 100.0
                    comparable_values.append(percent)
                    comparisons.append({
                        "snapshot_a": snapshot["id"],
                        "snapshot_b": other["id"],
                        "platform_a": snapshot["platform"],
                        "platform_b": other["platform"],
                        "price_a": float(price_a),
                        "price_b": float(other_price),
                        "difference_pct": percent,
                        "location": snapshot["location"],
                    })

        if not comparisons:
            return {
                "status": "insufficient_data",
                "data_scope": {
                    "restaurant": restaurant,
                    "platform": platform,
                    "country": country,
                    "city": city,
                    "location": location,
                    "days": days,
                    "observation_count": len(snapshots),
                    "comparable_item_count": 0,
                    "date_range": [snapshots[-1]["collected_at"], snapshots[0]["collected_at"]] if snapshots else None,
                    "platforms_included": sorted({row["platform"] for row in snapshots}),
                    "locations_included": sorted({row["location"] for row in snapshots if row["location"]}),
                },
                "price_difference": {"comparison_count": 0, "median_pct": None, "mean_pct": None, "p75": None, "p90": None, "items_gt_5_pct": None, "items_gt_10_pct": None, "items_gt_20_pct": None},
                "fee_difference": {"delivery_fee_diff": None, "service_fee_diff": None, "total_known_cost_diff": None, "basis": "insufficient_data"},
                "winner_frequency": {},
                "winner_stability": {"observations": 0, "winner_changes": 0, "stability_percentage": None},
                "limitations": ["No exact cross-platform item comparisons were available within the requested window."],
            }

        values_sorted = sorted(comparable_values)
        def _pct(value: float) -> float | None:
            if not values_sorted:
                return None
            index = (len(values_sorted) - 1) * value / 100.0
            lo = math.floor(index)
            hi = min(len(values_sorted) - 1, math.ceil(index))
            if lo == hi:
                return values_sorted[lo]
            ratio = index - lo
            return values_sorted[lo] + (values_sorted[hi] - values_sorted[lo]) * ratio
        price_difference = {
            "comparison_count": len(comparisons),
            "median_pct": median(values_sorted),
            "mean_pct": sum(values_sorted) / len(values_sorted),
            "p75": _pct(75),
            "p90": _pct(90),
            "items_gt_5_pct": sum(1 for value in values_sorted if value > 5.0) / len(values_sorted),
            "items_gt_10_pct": sum(1 for value in values_sorted if value > 10.0) / len(values_sorted),
            "items_gt_20_pct": sum(1 for value in values_sorted if value > 20.0) / len(values_sorted),
        }

        fee_rows = [
            {
                "platform": row["platform"],
                "delivery_fee": row["delivery_fee_aed"],
                "service_fee": row["service_fee_aed"],
                "discount": row["discount_aed"],
                "known_total": (row["delivery_fee_aed"] or 0) + (row["service_fee_aed"] or 0) - (row["discount_aed"] or 0),
            }
            for row in snapshots
        ]
        fees_by_platform: defaultdict[str, list[float]] = defaultdict(list)
        for row in fee_rows:
            if row["delivery_fee"] is not None:
                fees_by_platform[row["platform"] + ":delivery"].append(float(row["delivery_fee"]))
            if row["service_fee"] is not None:
                fees_by_platform[row["platform"] + ":service"].append(float(row["service_fee"]))
            if row["discount"] is not None:
                fees_by_platform[row["platform"] + ":discount"].append(float(row["discount"]))

        fee_difference = {
            "delivery_fee_diff": None,
            "service_fee_diff": None,
            "total_known_cost_diff": None,
            "basis": "observed_fee_difference",
        }
        delivery = sorted({value for key, values in fees_by_platform.items() if key.endswith(":delivery") for value in values})
        if len(delivery) >= 2:
            fee_difference["delivery_fee_diff"] = max(delivery) - min(delivery)
        service = sorted({value for key, values in fees_by_platform.items() if key.endswith(":service") for value in values})
        if len(service) >= 2:
            fee_difference["service_fee_diff"] = max(service) - min(service)
        totals = sorted({value for row in fee_rows for value in [row["known_total"]] if value is not None})
        if len(totals) >= 2:
            fee_difference["total_known_cost_diff"] = max(totals) - min(totals)

        winner_counts: defaultdict[str, int] = defaultdict(int)
        winner_stability_observations = 0
        winner_sequence: list[str] = []
        if comparisons:
            by_key = defaultdict(list)
            for comparison in comparisons:
                key = (comparison["snapshot_a"], comparison["snapshot_b"])
                by_key[key].append(comparison)
            for group in by_key.values():
                winner_platform = min(
                    ((group[0]["platform_a"], group[0]["price_a"]), (group[0]["platform_b"], group[0]["price_b"])),
                    key=lambda item: (item[1], item[0]),
                )[0]
                winner_counts[winner_platform] += 1
                winner_sequence.append(winner_platform)
                winner_stability_observations += 1

        winner_stability = {
            "observations": winner_stability_observations,
            "winner_changes": sum(1 for index in range(1, len(winner_sequence)) if winner_sequence[index] != winner_sequence[index - 1]),
            "stability_percentage": (1.0 - (sum(1 for index in range(1, len(winner_sequence)) if winner_sequence[index] != winner_sequence[index - 1]) / max(len(winner_sequence) - 1, 1))) if winner_sequence else None,
        }

        result = {
            "status": "ok" if comparable_values else "insufficient_data",
            "data_scope": {
                "restaurant": restaurant,
                "platform": platform,
                "country": country,
                "city": city,
                "location": location,
                "days": days,
                "observation_count": len(snapshots),
                "comparable_item_count": len(comparisons),
                "date_range": [snapshots[-1]["collected_at"], snapshots[0]["collected_at"]] if snapshots else None,
                "platforms_included": sorted({row["platform"] for row in snapshots}),
                "locations_included": sorted({row["location"] for row in snapshots if row["location"]}),
            },
            "price_difference": price_difference,
            "fee_difference": fee_difference,
            "winner_frequency": {platform: count / max(sum(winner_counts.values()) or 1, 1) for platform, count in sorted(winner_counts.items())},
            "winner_stability": winner_stability,
            "limitations": [
                "This analysis uses exact comparable menu-item observations only within the selected date window.",
                "No causal statement is made about whether price differences are driven by item pricing or fees; only observed differences are reported.",
                "Unmatched items are excluded from the price-difference analysis.",
            ],
        }
        if not comparable_values:
            result["status"] = "insufficient_data"
        return result
    finally:
        conn.close()


PRICE_GAP_SNAPSHOT_PAIR_WINDOW_HOURS = 24
PRICE_GAP_MINIMUM_ITEMS_FOR_WINNER = 3


def _linear_percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * percentile / 100
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def get_price_gap_analysis(
    *, restaurant: str, country: str, city: str, location: str,
    platform_a: str, platform_b: str, days: int = 30, item_limit: int = 200,
) -> dict[str, Any]:
    """Compare valid menu prices joined only through exact confirmed mappings.

    Snapshot pairs are matched one-to-one by nearest collection time within 24 hours.
    The current winner is reported only when at least three items are comparable and
    one platform is cheaper for a strict majority of those items.
    """
    if days <= 0 or item_limit <= 0:
        raise ValueError("days and item_limit must be positive")
    if platform_a.strip().casefold() == platform_b.strip().casefold():
        raise ValueError("platform_a and platform_b must be different")

    empty_summary = {
        "comparable_item_count": 0,
        "median_absolute_price_gap": None,
        "median_percentage_price_gap": None,
        "p90_absolute_price_gap": None,
        "p90_percentage_price_gap": None,
        "items_over_5_percent_more_expensive": 0,
        "percentage_over_5_percent_more_expensive": None,
        "items_over_10_percent_more_expensive": 0,
        "percentage_over_10_percent_more_expensive": None,
        "platform_a_cheaper_count": 0,
        "platform_b_cheaper_count": 0,
        "equal_price_count": 0,
        "platform_winner": None,
        "winner_status": "insufficient_data",
    }
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    try:
        canonical_restaurant = _canonical_restaurant(restaurant)
        mappings = conn.execute(
            """
            SELECT m.platform, m.canonical_item_id, m.platform_item_name,
                   m.normalized_name, c.canonical_name, c.normalized_name AS canonical_normalized
            FROM item_mappings m
            JOIN canonical_items c ON c.id = m.canonical_item_id
            WHERE LOWER(CASE WHEN LOWER(c.restaurant) = 'saravana bhavan'
                             THEN 'saravanaa bhavan' ELSE c.restaurant END) = LOWER(?)
              AND LOWER(m.platform) IN (LOWER(?), LOWER(?))
              AND m.status = 'confirmed'
              AND m.match_method = 'exact_normalized'
              AND m.normalized_name = c.normalized_name
            """,
            (canonical_restaurant, platform_a, platform_b),
        ).fetchall()
        mappings_by_platform: dict[str, dict[int, dict[str, Any]]] = defaultdict(dict)
        mapping_index: dict[str, dict[str, tuple[int, dict[str, Any]] | None]] = defaultdict(dict)
        for mapping in mappings:
            if normalize_item_name(mapping["platform_item_name"]) != mapping["normalized_name"]:
                continue
            platform_key = mapping["platform"].casefold()
            mapping_data = dict(mapping)
            mappings_by_platform[platform_key][mapping["canonical_item_id"]] = mapping_data
            previous = mapping_index[platform_key].get(mapping["normalized_name"])
            if previous is None and mapping["normalized_name"] not in mapping_index[platform_key]:
                mapping_index[platform_key][mapping["normalized_name"]] = (mapping["canonical_item_id"], mapping_data)
            elif previous is not None and previous[0] != mapping["canonical_item_id"]:
                mapping_index[platform_key][mapping["normalized_name"]] = None

        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        snapshots = conn.execute(
            """
            SELECT * FROM restaurant_snapshots
            WHERE LOWER(CASE WHEN LOWER(restaurant) = 'saravana bhavan'
                             THEN 'saravanaa bhavan' ELSE restaurant END) = LOWER(?)
              AND LOWER(country) = LOWER(?) AND LOWER(city) = LOWER(?)
              AND LOWER(COALESCE(location, '')) = LOWER(?)
              AND LOWER(platform) IN (LOWER(?), LOWER(?))
            ORDER BY collected_at, id
            """,
            (canonical_restaurant, country, city, location, platform_a, platform_b),
        ).fetchall()
        by_platform: dict[str, list[tuple[sqlite3.Row, datetime]]] = defaultdict(list)
        for snapshot in snapshots:
            collected = _parse_snapshot_time(snapshot["collected_at"])
            if collected is None or collected < cutoff:
                continue
            by_platform[snapshot["platform"].casefold()].append((snapshot, collected))

        actual_platform_a = next((row[0]["platform"] for row in by_platform[platform_a.casefold()]), platform_a)
        actual_platform_b = next((row[0]["platform"] for row in by_platform[platform_b.casefold()]), platform_b)
        a_snapshots = by_platform[platform_a.casefold()]
        b_snapshots = by_platform[platform_b.casefold()]
        possible_pairs = [
            (abs((time_a - time_b).total_seconds()), row_a, time_a, row_b, time_b)
            for row_a, time_a in a_snapshots
            for row_b, time_b in b_snapshots
            if abs((time_a - time_b).total_seconds()) <= PRICE_GAP_SNAPSHOT_PAIR_WINDOW_HOURS * 3600
        ]
        possible_pairs.sort(key=lambda entry: (entry[0], max(entry[2], entry[4]), entry[1]["id"], entry[3]["id"]))
        used_a: set[int] = set()
        used_b: set[int] = set()
        snapshot_pairs = []
        for _, row_a, time_a, row_b, time_b in possible_pairs:
            if row_a["id"] in used_a or row_b["id"] in used_b:
                continue
            used_a.add(row_a["id"])
            used_b.add(row_b["id"])
            snapshot_pairs.append((row_a, time_a, row_b, time_b))
        snapshot_pairs.sort(key=lambda pair: (max(pair[1], pair[3]), pair[0]["id"], pair[2]["id"]))

        def mapped_snapshot_prices(snapshot: sqlite3.Row) -> dict[int, dict[str, Any]]:
            mappings_for_platform = mapping_index[snapshot["platform"].casefold()]
            if not mappings_for_platform:
                return {}
            rows = conn.execute(
                "SELECT item_name, price_aed, available FROM menu_items WHERE snapshot_id = ? ORDER BY id",
                (snapshot["id"],),
            ).fetchall()
            prices: dict[int, dict[str, Any]] = {}
            for item in rows:
                if item["available"] is not None and str(item["available"]).strip().casefold() in {"0", "false", "no"}:
                    continue
                normalized_name = normalize_item_name(item["item_name"] or "")
                price = _safe_float(item["price_aed"])
                if not normalized_name or price is None or price <= 0:
                    continue
                mapping_entry = mappings_for_platform.get(normalized_name)
                if mapping_entry is None:
                    continue
                canonical_id, mapping = mapping_entry
                prices.setdefault(canonical_id, {
                    "canonical_name": mapping["canonical_name"],
                    "item_name": item["item_name"],
                    "price": price,
                })
            return prices

        comparison_history: dict[int, list[dict[str, Any]]] = defaultdict(list)
        latest_comparison: dict[str, Any] | None = None
        fee_history: list[dict[str, float | None]] = []
        for row_a, time_a, row_b, time_b in snapshot_pairs:
            prices_a = mapped_snapshot_prices(row_a)
            prices_b = mapped_snapshot_prices(row_b)
            items = []
            for canonical_id in sorted(prices_a.keys() & prices_b.keys()):
                item_a = prices_a[canonical_id]
                item_b = prices_b[canonical_id]
                difference = item_a["price"] - item_b["price"]
                lower_price = min(item_a["price"], item_b["price"])
                percentage_gap = abs(difference) / lower_price * 100
                cheaper_platform = actual_platform_a if difference < 0 else actual_platform_b if difference > 0 else None
                result_item = {
                    "canonical_item_id": canonical_id,
                    "canonical_name": item_a["canonical_name"],
                    "item_a": item_a["item_name"],
                    "item_b": item_b["item_name"],
                    "price_a": item_a["price"],
                    "price_b": item_b["price"],
                    "price_difference_a_minus_b": difference,
                    "absolute_price_gap": abs(difference),
                    "percentage_price_gap": percentage_gap,
                    "cheaper_platform": cheaper_platform,
                }
                items.append(result_item)
                comparison_history[canonical_id].append({
                    "collected_at": max(time_a, time_b).isoformat(),
                    "cheaper_platform": cheaper_platform or "equal",
                    "price_a": item_a["price"],
                    "price_b": item_b["price"],
                })

            fee_rows = conn.execute(
                """
                SELECT snapshot_id, delivery_fee_aed, service_fee_aed
                FROM fee_observations WHERE snapshot_id IN (?, ?)
                ORDER BY id
                """,
                (row_a["id"], row_b["id"]),
            ).fetchall()
            fees_by_snapshot: dict[int, dict[str, float | None]] = {}
            for fee_row in fee_rows:
                fees_by_snapshot[fee_row["snapshot_id"]] = {
                    "delivery": _safe_float(fee_row["delivery_fee_aed"]),
                    "service": _safe_float(fee_row["service_fee_aed"]),
                }
            fees_a = fees_by_snapshot.get(row_a["id"], {})
            fees_b = fees_by_snapshot.get(row_b["id"], {})
            fee_history.append({
                "_snapshot_a": row_a["id"],
                "_snapshot_b": row_b["id"],
                "delivery_fee_difference_a_minus_b": (
                    fees_a["delivery"] - fees_b["delivery"]
                    if fees_a.get("delivery") is not None and fees_b.get("delivery") is not None
                    and fees_a["delivery"] >= 0 and fees_b["delivery"] >= 0 else None
                ),
                "service_fee_difference_a_minus_b": (
                    fees_a["service"] - fees_b["service"]
                    if fees_a.get("service") is not None and fees_b.get("service") is not None
                    and fees_a["service"] >= 0 and fees_b["service"] >= 0 else None
                ),
                "food_price_median_difference_a_minus_b": median(
                    [item["price_difference_a_minus_b"] for item in items]
                ) if items else None,
            })
            if items:
                latest_comparison = {
                    "snapshot_a": row_a["id"],
                    "snapshot_b": row_b["id"],
                    "collected_at_a": row_a["collected_at"],
                    "collected_at_b": row_b["collected_at"],
                    "items": sorted(items, key=lambda item: (item["canonical_name"].casefold(), item["canonical_item_id"])),
                }

        if latest_comparison is None:
            return {
                "status": "insufficient_data",
                "scope": {
                    "restaurant": restaurant, "country": country, "city": city, "location": location,
                    "platform_a": actual_platform_a, "platform_b": actual_platform_b, "days": days,
                    "mapping_rule": "confirmed exact_normalized mappings only",
                    "snapshot_pair_window_hours": PRICE_GAP_SNAPSHOT_PAIR_WINDOW_HOURS,
                },
                "summary": empty_summary,
                "latest_comparison": None,
                "fee_comparison": None,
                "historical_cheapest_changes": {"observation_transitions": 0, "changes": 0, "change_rate": None, "by_item": []},
                "matched_snapshot_pair_count": len(snapshot_pairs),
                "limitations": ["No valid exact-confirmed mapped item prices were paired across the requested platforms and location."],
            }

        items = latest_comparison["items"]
        absolute_gaps = [item["absolute_price_gap"] for item in items]
        percentage_gaps = [item["percentage_price_gap"] for item in items]
        a_cheaper = sum(1 for item in items if item["price_difference_a_minus_b"] < 0)
        b_cheaper = sum(1 for item in items if item["price_difference_a_minus_b"] > 0)
        equal = len(items) - a_cheaper - b_cheaper
        over_5 = sum(1 for gap in percentage_gaps if gap > 5)
        over_10 = sum(1 for gap in percentage_gaps if gap > 10)
        winner = None
        winner_status = "insufficient_data"
        if len(items) >= PRICE_GAP_MINIMUM_ITEMS_FOR_WINNER:
            winner_status = "no_clear_winner"
            if a_cheaper > len(items) / 2:
                winner, winner_status = actual_platform_a, "winner"
            elif b_cheaper > len(items) / 2:
                winner, winner_status = actual_platform_b, "winner"
        summary = {
            "comparable_item_count": len(items),
            "median_absolute_price_gap": median(absolute_gaps),
            "median_percentage_price_gap": median(percentage_gaps),
            "p90_absolute_price_gap": _linear_percentile(absolute_gaps, 90),
            "p90_percentage_price_gap": _linear_percentile(percentage_gaps, 90),
            "items_over_5_percent_more_expensive": over_5,
            "percentage_over_5_percent_more_expensive": over_5 / len(items) * 100,
            "items_over_10_percent_more_expensive": over_10,
            "percentage_over_10_percent_more_expensive": over_10 / len(items) * 100,
            "platform_a_cheaper_count": a_cheaper,
            "platform_b_cheaper_count": b_cheaper,
            "equal_price_count": equal,
            "platform_winner": winner,
            "winner_status": winner_status,
        }

        fee_comparison = {
            "basis": "paired fee_observations; signed differences are platform_a minus platform_b",
            "paired_snapshot_count": len(fee_history),
            "fee_observation_pair_count": sum(
                row["delivery_fee_difference_a_minus_b"] is not None
                or row["service_fee_difference_a_minus_b"] is not None
                for row in fee_history
            ),
            "latest": (
                {
                    key: value for key, value in next(
                        row for row in reversed(fee_history)
                        if row["_snapshot_a"] == latest_comparison["snapshot_a"]
                        and row["_snapshot_b"] == latest_comparison["snapshot_b"]
                    ).items()
                    if not key.startswith("_")
                }
                if latest_comparison is not None and fee_history else None
            ),
            "median_delivery_fee_difference_a_minus_b": median([
                row["delivery_fee_difference_a_minus_b"] for row in fee_history
                if row["delivery_fee_difference_a_minus_b"] is not None
            ]) if any(row["delivery_fee_difference_a_minus_b"] is not None for row in fee_history) else None,
            "median_service_fee_difference_a_minus_b": median([
                row["service_fee_difference_a_minus_b"] for row in fee_history
                if row["service_fee_difference_a_minus_b"] is not None
            ]) if any(row["service_fee_difference_a_minus_b"] is not None for row in fee_history) else None,
            "median_food_price_difference_a_minus_b": median([
                row["food_price_median_difference_a_minus_b"] for row in fee_history
                if row["food_price_median_difference_a_minus_b"] is not None
            ]) if any(row["food_price_median_difference_a_minus_b"] is not None for row in fee_history) else None,
        }

        by_item_changes = []
        total_transitions = total_changes = 0
        for canonical_id, history in sorted(comparison_history.items()):
            transitions = max(len(history) - 1, 0)
            changes = sum(1 for index in range(1, len(history)) if history[index]["cheaper_platform"] != history[index - 1]["cheaper_platform"])
            total_transitions += transitions
            total_changes += changes
            by_item_changes.append({
                "canonical_item_id": canonical_id,
                "canonical_name": mappings_by_platform[platform_a.casefold()][canonical_id]["canonical_name"],
                "observations": len(history),
                "changes": changes,
                "change_rate": changes / transitions if transitions else None,
            })

        limitations = [
            "Only menu_items with valid positive prices, available status, and confirmed exact_normalized mappings are included.",
            "Snapshot pairs are matched one-to-one by nearest collection time within 24 hours; unmatched snapshots are excluded.",
            f"A platform winner requires at least {PRICE_GAP_MINIMUM_ITEMS_FOR_WINNER} comparable items and a strict majority of cheaper items.",
            "Fee differences use fee_observations attached to the paired snapshots; missing or invalid fees remain unavailable.",
        ]
        return {
            "status": "ok",
            "scope": {
                "restaurant": restaurant, "country": country, "city": city, "location": location,
                "platform_a": actual_platform_a, "platform_b": actual_platform_b, "days": days,
                "mapping_rule": "confirmed exact_normalized mappings only",
                "snapshot_pair_window_hours": PRICE_GAP_SNAPSHOT_PAIR_WINDOW_HOURS,
            },
            "summary": summary,
            "latest_comparison": {
                **{key: value for key, value in latest_comparison.items() if key != "items"},
                "items": items[:item_limit],
                "items_returned": min(len(items), item_limit),
            },
            "fee_comparison": fee_comparison,
            "historical_cheapest_changes": {
                "observation_transitions": total_transitions,
                "changes": total_changes,
                "change_rate": total_changes / total_transitions if total_transitions else None,
                "by_item": by_item_changes,
            },
            "matched_snapshot_pair_count": len(snapshot_pairs),
            "limitations": limitations,
        }
    finally:
        conn.close()


def get_restaurant_parity(
    *,
    restaurant: str,
    country: str,
    city: str,
    location: str,
    limit: int = 200,
) -> dict[str, Any]:
    if limit <= 0:
        raise ValueError("limit must be positive")
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    conn.create_function("cartly_location_matches", 2, _location_matches)
    try:
        latest_by_platform: dict[str, dict[str, Any]] = {}
        platform_states: list[dict[str, Any]] = []
        latest_states = _latest_location_menu_states(
            conn, restaurant=restaurant, country=country, city=city, location=location,
        )
        for platform, state in latest_states.items():
            snapshot = state["snapshot"]
            freshness = (
                get_snapshot_freshness(state["collected_at"])
                if state["collected_at"] else {
                    "age_minutes": None, "freshness_status": None,
                    "freshness_label": None, "should_refresh": True,
                }
            )
            if state["status"] != "available":
                freshness["should_refresh"] = True
            platform_states.append({
                "platform": platform,
                "available": state["status"] == "available",
                "current_availability": state["status"],
                "latest_collection_status": state["latest_collection_status"],
                "snapshot_id": snapshot["id"] if snapshot is not None else None,
                "location": snapshot["location"] if snapshot is not None else None,
                "collected_at": state["collected_at"],
                **freshness,
            })
            if snapshot is not None and state["status"] == "available":
                latest_by_platform[platform.casefold()] = dict(snapshot)

        platform_data: dict[str, dict[str, dict[str, Any]]] = {}
        for platform_key, snapshot in latest_by_platform.items():
            rows = conn.execute(
                "SELECT item_name, price_aed, available FROM menu_items WHERE snapshot_id = ? ORDER BY id",
                (snapshot["id"],),
            ).fetchall()
            grouped: dict[str, dict[str, Any]] = {}
            for row in rows:
                normalized = _normalize_name(row["item_name"])
                if not normalized:
                    continue
                grouped[normalized] = {
                    "name": row["item_name"],
                    "price": (
                        numeric_price
                        if (numeric_price := _safe_float(row["price_aed"])) is not None
                        and numeric_price > 0
                        and row["available"] != 0
                        else None
                    ),
                    "available": None if row["available"] is None else bool(int(row["available"])),
                }
            platform_data[platform_key] = {"snapshot": snapshot, "items": grouped}

        price_mismatches: list[dict[str, Any]] = []
        missing_items: list[dict[str, Any]] = []
        availability_differences: list[dict[str, Any]] = []
        price_changes: list[dict[str, Any]] = []
        platform_names = [data["snapshot"]["platform"] for data in platform_data.values()]
        all_keys = set().union(*(set(data["items"]) for data in platform_data.values()))

        for item_key in sorted(all_keys):
            item_entries = {platform: data["items"].get(item_key) for platform, data in platform_data.items() if item_key in data["items"]}
            platforms_with_item = list(item_entries)
            if len(platforms_with_item) >= 2:
                prices = [(platform, entry["price"]) for platform, entry in item_entries.items() if entry and entry["price"] is not None]
                if len(prices) >= 2:
                    by_price = sorted(prices, key=lambda pair: (pair[1], pair[0]))
                    reference_platform, reference_price = by_price[0]
                    for platform, price in by_price[1:]:
                        if price is None or reference_price is None:
                            continue
                        delta = price - reference_price
                        pct = ((delta / reference_price) * 100.0) if reference_price else None
                        if abs(delta) > 0:
                            price_mismatches.append({
                                "item": item_key,
                                "reference_platform": reference_platform,
                                "reference_price": reference_price,
                                "other_platform": platform,
                                "other_price": price,
                                "absolute_change": float(delta),
                                "percentage_change": pct,
                            })
            if len(platforms_with_item) == 1:
                platform, entry = next(iter(item_entries.items()))
                missing_items.append({
                    "item": item_key,
                    "available_on": platform,
                    "missing_from": [name for name in platform_names if name != platform],
                    "platform_price": entry["price"],
                })
            for platform, item in item_entries.items():
                for other_platform, other_item in item_entries.items():
                    if platform == other_platform:
                        continue
                    if item and other_item and item.get("available") is not None and other_item.get("available") is not None and item["available"] != other_item["available"]:
                        availability_differences.append({
                            "item": item_key,
                            "platform_a": platform,
                            "platform_b": other_platform,
                            "platform_a_available": item["available"],
                            "platform_b_available": other_item["available"],
                        })

        for platform_key, state in latest_states.items():
            snapshot = state["snapshot"]
            platform_name = snapshot["platform"] if snapshot is not None else platform_key
            history_rows = conn.execute(
                """
                SELECT m.item_name, m.price_aed, m.available, s.collected_at
                FROM menu_items m
                JOIN restaurant_snapshots s ON s.id = m.snapshot_id
                WHERE LOWER(s.platform) = LOWER(?)
                  AND CASE WHEN LOWER(s.restaurant) = 'saravana bhavan' THEN 'saravanaa bhavan' ELSE LOWER(s.restaurant) END = LOWER(?)
                  AND LOWER(s.country) = LOWER(?)
                  AND LOWER(s.city) = LOWER(?)
                  AND cartly_location_matches(s.location, ?) = 1
                ORDER BY s.collected_at DESC, s.id DESC
                """,
                (platform_name, _canonical_restaurant(restaurant), country, city, location),
            ).fetchall()
            history_by_item: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for row in history_rows:
                normalized = _normalize_name(row["item_name"])
                numeric_price = _safe_float(row["price_aed"])
                if not normalized or numeric_price is None or numeric_price <= 0:
                    continue
                history_by_item[normalized].append({
                    "item_name": row["item_name"],
                    "price": numeric_price,
                    "available": row["available"],
                    "collected_at": row["collected_at"],
                })
            for item_key, values in history_by_item.items():
                if len(values) < 2:
                    continue
                values_sorted = sorted(values, key=lambda entry: (entry["collected_at"] or "", entry["item_name"]))
                previous = values_sorted[-2]
                current = values_sorted[-1]
                if previous["price"] is None or current["price"] is None:
                    continue
                delta = current["price"] - previous["price"]
                pct = ((delta / previous["price"]) * 100.0) if previous["price"] else None
                price_changes.append({
                    "platform": platform_name,
                    "item": item_key,
                    "previous_price": previous["price"],
                    "current_price": current["price"],
                    "absolute_change": float(delta),
                    "percentage_change": pct,
                    "observed_at": current["collected_at"],
                })

        summary = {
            "platform_count": len(platform_data),
            "price_mismatch_count": len(price_mismatches),
            "missing_item_count": len(missing_items),
            "price_change_count": len(price_changes),
        }
        limitations = [
            "Price differences are observed among exact normalized menu items only and do not imply consumer demand or profitability.",
            "Availability differences are reported only when the platform explicitly provided availability information.",
            "Price-change checks compare the newest observation to the immediately previous observation for that item and platform.",
        ]
        if len(platform_data) < 2:
            limitations.append("Fewer than two valid platforms were available for comparison at this restaurant and location.")
        result_sections = {
            "price_mismatches": price_mismatches,
            "missing_items": missing_items,
            "price_changes": price_changes,
            "availability_differences": availability_differences,
        }
        return {
            "status": "ok" if summary["platform_count"] >= 2 else "insufficient_data",
            "restaurant": _canonical_restaurant(restaurant),
            "country": country,
            "city": city,
            "location": location,
            "platforms": platform_names,
            "platform_states": platform_states,
            "price_mismatches": price_mismatches[:limit],
            "missing_items": missing_items[:limit],
            "price_changes": price_changes[:limit],
            "availability_differences": availability_differences[:limit],
            "summary": summary,
            "limit": limit,
            "truncated_sections": [name for name, rows in result_sections.items() if len(rows) > limit],
            "limitations": limitations,
        }
    finally:
        conn.close()


DATA_QUALITY_CHECKS = [
    "duplicate_snapshots", "empty_menus", "valid_item_prices", "required_snapshot_identity",
    "plausible_fees", "item_count_changes", "valid_unique_item_names", "collection_timestamps",
    "duplicate_name_classification", "source_price_reasons", "source_menu_state",
    "collection_run_outcomes", "canonical_mapping_coverage", "snapshot_freshness",
    "suspicious_price_jumps",
]


def _price_issue_reason(value: Any) -> str | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return "missing_source_value"
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return "malformed_source_value"
    if not math.isfinite(numeric):
        return "non_finite_source_value"
    if numeric <= 0:
        return "non_positive_source_value"
    return None


def _snapshot_menu_condition(
    snapshot: sqlite3.Row | dict[str, Any], *, menu_count: int, legacy_item_count: int,
) -> str:
    snapshot_values = dict(snapshot)
    if menu_count > 0:
        return "menu_available"
    if legacy_item_count > 0:
        return "legacy_partial_snapshot"
    if snapshot_values.get("store_open") == 0 or str(snapshot_values.get("menu_status") or "").casefold() == "closed":
        return "closed_or_unavailable_menu"
    if str(snapshot_values.get("menu_status") or "").casefold() == "empty":
        return "source_returned_empty_menu"
    return "empty_menu_source_state_unknown"


def classify_duplicate_menu_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Classify normalized-name duplicates without changing their persisted rows."""
    if len(records) < 2:
        raise ValueError("At least two records are required to classify a duplicate group")
    names = sorted({str(record.get("item_name") or "") for record in records}, key=str.casefold)
    if any(_is_modifier_or_addon(name, record.get("category"))
           for record in records for name in [str(record.get("item_name") or "")]):
        classification = "legitimate_variant_or_modifier"
        rationale = "A source name or category explicitly identifies an add-on, modifier, topping, dip, sauce, or option."
    else:
        signatures = {
            (
                record.get("item_name"), record.get("category"), repr(record.get("price_aed")),
                record.get("available"), record.get("platform_item_id"),
            )
            for record in records
        }
        if len(signatures) == 1:
            classification = "exact_duplicate_records"
            rationale = "All persisted source fields are identical across the duplicate records."
        elif len(names) == 1:
            classification = "same_source_item_multiple_records"
            rationale = "The display name repeats, but at least one source attribute differs."
        else:
            classification = "normalization_collision"
            rationale = "Distinct original names collapse to the same normalized name."
    return {
        "classification": classification,
        "rationale": rationale,
        "normalized_name": normalize_item_name(names[0]),
        "original_names": names,
        "duplicate_count": len(records) - 1,
        "record_count": len(records),
    }


def get_data_quality_report() -> dict[str, Any]:
    conn = connect_database()
    conn.row_factory = sqlite3.Row
    issues: list[dict[str, Any]] = []

    def add_issue(
        issue_type: str,
        message: str,
        *,
        severity: str = "medium",
        status: str = "warning",
        restaurant: str | None = None,
        platform: str | None = None,
        location: str | None = None,
        snapshot_id: int | None = None,
        **details: Any,
    ) -> None:
        issues.append({
            "status": status,
            "severity": severity,
            "restaurant": restaurant,
            "platform": platform,
            "location": location,
            "snapshot_id": snapshot_id,
            "issue_type": issue_type,
            "type": issue_type,
            "message": message,
            **details,
        })

    try:
        duplicate_rows = conn.execute(
            """
            SELECT platform, country, city, restaurant, location, collected_at, COUNT(*) AS count
            FROM restaurant_snapshots
            GROUP BY platform, country, city, restaurant, location, collected_at
            HAVING COUNT(*) > 1
            """
        ).fetchall()
        for row in duplicate_rows:
            add_issue(
                "duplicate_snapshot",
                "Duplicate snapshot time detected for the same restaurant and location.",
                severity="low", restaurant=row["restaurant"], platform=row["platform"],
                location=row["location"], collected_at=row["collected_at"], count=row["count"],
            )

        empty_menu_rows = conn.execute(
            """
            SELECT s.id AS snapshot_id, s.restaurant, s.platform, s.location, s.menu_status,
                   s.store_open,
                   COUNT(DISTINCT m.id) AS menu_count,
                   (SELECT COUNT(*) FROM item_prices p WHERE p.snapshot_id = s.id) AS item_price_count
            FROM restaurant_snapshots s
            LEFT JOIN menu_items m ON m.snapshot_id = s.id
            GROUP BY s.id
            HAVING COUNT(DISTINCT m.id) = 0
            """
        ).fetchall()
        for row in empty_menu_rows:
            context = {
                "restaurant": row["restaurant"], "platform": row["platform"],
                "location": row["location"], "snapshot_id": row["snapshot_id"],
            }
            if row["item_price_count"] > 0:
                add_issue(
                    "legacy_item_prices_only",
                    "Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu.",
                    severity="low", status="info", **context,
                    item_price_count=row["item_price_count"], reason="legacy_partial_snapshot",
                )
                continue
            menu_status = str(row["menu_status"] or "").casefold()
            closed = row["store_open"] == 0 or menu_status == "closed"
            if closed:
                reason = "restaurant_closed_or_unavailable"
                severity = "low"
                message = "The source reported a closed/unavailable restaurant with no menu rows."
            elif menu_status == "empty":
                reason = "source_returned_empty_menu"
                severity = "medium"
                message = "The collector received an explicit empty source menu."
            else:
                reason = "source_state_unavailable"
                severity = "medium"
                message = "Snapshot has no menu rows and does not record whether the source was empty or closed."
            add_issue("empty_menu", message, severity=severity, **context,
                      menu_status=row["menu_status"], store_open=row["store_open"], reason=reason)

        snapshot_rows = conn.execute("SELECT * FROM restaurant_snapshots ORDER BY collected_at, id").fetchall()
        counts_by_snapshot = _distinct_menu_item_counts(conn)
        snapshots_by_context: dict[tuple[str, str, str, str, str], list[sqlite3.Row]] = defaultdict(list)
        for row in snapshot_rows:
            snapshots_by_context[tuple(
                str(row[key] or "").casefold()
                for key in ("restaurant", "platform", "country", "city", "location")
            )].append(row)

            if any(not str(row[key] or "").strip() for key in ("restaurant", "platform", "country", "city", "location")):
                add_issue("invalid_identity", "Snapshot is missing restaurant, platform, market, or location identity.",
                          severity="high", restaurant=row["restaurant"], platform=row["platform"],
                          location=row["location"], snapshot_id=row["id"])

            for fee_column in ("delivery_fee_aed", "service_fee_aed", "discount_aed"):
                fee = _safe_float(row[fee_column])
                if fee is not None and (fee < 0 or fee > 1000):
                    add_issue("impossible_fee", f"{fee_column} is outside the accepted range of 0 to 1000 AED.",
                              severity="high", restaurant=row["restaurant"], platform=row["platform"],
                              location=row["location"], snapshot_id=row["id"],
                              fee_type=fee_column, value=fee)

        for rows in snapshots_by_context.values():
            for position, snapshot in enumerate(rows):
                if position == 0:
                    continue
                recent_counts = [counts_by_snapshot.get(previous["id"], 0) for previous in rows[max(0, position - 5):position]]
                baseline = median(recent_counts) if recent_counts else 0
                current_count = counts_by_snapshot.get(snapshot["id"], 0)
                if baseline >= 5 and (current_count < baseline * 0.5 or current_count > baseline * 2):
                    add_issue("extreme_item_count_change", "Menu item count changed by more than 50% versus recent snapshots.",
                              severity="medium", restaurant=snapshot["restaurant"],
                              platform=snapshot["platform"], location=snapshot["location"],
                              snapshot_id=snapshot["id"], item_count=current_count,
                              recent_median_item_count=baseline)

        menu_rows = conn.execute(
            """SELECT m.id AS menu_item_id, s.id AS snapshot_id, s.restaurant, s.platform,
                 s.country, s.city, s.location, s.collected_at,
                 m.item_name, m.price_aed, m.category, m.available,
                      m.platform_item_id
               FROM menu_items m JOIN restaurant_snapshots s ON s.id = m.snapshot_id
             ORDER BY s.collected_at, s.id"""
        ).fetchall()
        duplicates_by_snapshot_name: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)
        prices_by_item_context: defaultdict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
        for row in menu_rows:
            normalized = normalize_item_name(row["item_name"] or "")
            if not normalized:
                add_issue("malformed_collection_result", "Menu item has a missing or malformed name.",
                          severity="high", restaurant=row["restaurant"], platform=row["platform"],
                          location=row["location"], snapshot_id=row["snapshot_id"],
                          menu_item_id=row["menu_item_id"], item_name=row["item_name"],
                          reason="missing_item_name")
            else:
                duplicates_by_snapshot_name[(row["snapshot_id"], normalized)].append(dict(row))

            price_reason = _price_issue_reason(row["price_aed"])
            if price_reason == "missing_source_value":
                if row["available"] != 0:
                    add_issue("missing_price", "Menu item has no source price value.", severity="medium",
                              restaurant=row["restaurant"], platform=row["platform"],
                              location=row["location"], snapshot_id=row["snapshot_id"],
                              menu_item_id=row["menu_item_id"], item_name=row["item_name"],
                              source_value=row["price_aed"], reason=price_reason)
            elif price_reason is not None:
                add_issue("invalid_price", "Menu item source price is malformed, non-finite, zero, or negative.",
                          severity="high", restaurant=row["restaurant"], platform=row["platform"],
                          location=row["location"], snapshot_id=row["snapshot_id"],
                          menu_item_id=row["menu_item_id"], item_name=row["item_name"],
                          source_value=row["price_aed"], price_issue_reason=price_reason,
                                  value=row["price_aed"], unavailable=row["available"] == 0)
            else:
                prices_by_item_context[tuple(
                    str(row[key] or "").casefold()
                    for key in ("restaurant", "platform", "country", "city", "location")
                ) + (normalized,)].append({
                    "snapshot_id": row["snapshot_id"],
                    "collected_at": row["collected_at"],
                    "price": float(row["price_aed"]),
                    "restaurant": row["restaurant"],
                    "platform": row["platform"],
                    "location": row["location"],
                    "item_name": row["item_name"],
                })

        for observations in prices_by_item_context.values():
            previous = None
            for observation in observations:
                if previous is not None and observation["snapshot_id"] == previous["snapshot_id"]:
                    continue
                if previous is not None:
                    ratio = max(previous["price"], observation["price"]) / min(
                        previous["price"], observation["price"]
                    )
                    if ratio >= 3:
                        add_issue(
                            "suspicious_price_jump",
                            "Source price changed by at least 3x from the previous valid observation; review the source values.",
                            severity="medium", restaurant=observation["restaurant"],
                            platform=observation["platform"], location=observation["location"],
                            snapshot_id=observation["snapshot_id"],
                            item_name=observation["item_name"],
                            previous_price=previous["price"], current_price=observation["price"],
                            change_multiple=round(ratio, 2),
                        )
                previous = observation

        duplicate_classification_counts: defaultdict[str, int] = defaultdict(int)
        for (snapshot_id, normalized), records in duplicates_by_snapshot_name.items():
            if len(records) < 2:
                continue
            classification = classify_duplicate_menu_records(records)
            duplicate_classification_counts[classification["classification"]] += classification["duplicate_count"]
            first = records[0]
            severity = "low" if classification["classification"] in {
                "exact_duplicate_records", "legitimate_variant_or_modifier"
            } else "medium"
            add_issue(
                "duplicate_normalized_item",
                classification["rationale"],
                severity=severity,
                status="info" if severity == "low" else "warning",
                restaurant=first["restaurant"], platform=first["platform"],
                location=first["location"], snapshot_id=snapshot_id,
                normalized_name=normalized,
                original_names=classification["original_names"],
                item_name=classification["original_names"][0],
                duplicate_of=(classification["original_names"][1]
                              if len(classification["original_names"]) > 1
                              else classification["original_names"][0]),
                duplicate_count=classification["duplicate_count"],
                record_count=classification["record_count"],
                classification=classification["classification"],
                source_records=[
                    {
                        "menu_item_id": record["menu_item_id"],
                        "item_name": record["item_name"],
                        "category": record["category"],
                        "price_aed": record["price_aed"],
                        "available": record["available"],
                        "platform_item_id": record["platform_item_id"],
                    }
                    for record in records
                ],
            )

        legacy_price_rows = conn.execute(
            """SELECT p.id AS item_price_id, p.snapshot_id, p.item_name, p.price_aed,
                      s.restaurant, s.platform, s.location
               FROM item_prices p JOIN restaurant_snapshots s ON s.id = p.snapshot_id
               WHERE p.price_aed IS NOT NULL"""
        ).fetchall()
        for row in legacy_price_rows:
            price_reason = _price_issue_reason(row["price_aed"])
            if price_reason is not None:
                add_issue("invalid_price", "Requested-item source price is malformed, non-finite, zero, or negative.",
                          severity="high", restaurant=row["restaurant"], platform=row["platform"],
                          location=row["location"], snapshot_id=row["snapshot_id"],
                          item_price_id=row["item_price_id"], item_name=row["item_name"],
                          source_value=row["price_aed"], price_issue_reason=price_reason,
                          value=row["price_aed"], source_table="item_prices")

        missing_timestamp_rows = conn.execute(
            "SELECT id, platform, restaurant, location FROM restaurant_snapshots WHERE collected_at IS NULL OR collected_at = ''"
        ).fetchall()
        for row in missing_timestamp_rows:
            add_issue("missing_collection_timestamp", "Snapshot is missing a valid collection timestamp.",
                      severity="high", snapshot_id=row["id"], platform=row["platform"],
                      restaurant=row["restaurant"], location=row["location"])

        failed_runs = conn.execute(
            "SELECT id, platform, restaurant, location, status, error_message FROM collection_runs WHERE LOWER(status) IN ('failed', 'partial')"
        ).fetchall()
        for row in failed_runs:
            error_message = row["error_message"] or f"Collection run status is {row['status']}."
            if row["status"].casefold() == "partial":
                issue_type = "partial_collection_run"
                reason = "partial_collection"
            elif "parser_error:" in error_message.casefold():
                issue_type = "parser_failure"
                reason = "parser_failure"
            else:
                issue_type = "failed_collection_run"
                reason = "collector_or_source_failure"
            add_issue(issue_type, error_message, severity="high", platform=row["platform"],
                      restaurant=row["restaurant"], location=row["location"],
                      collection_run_id=row["id"], reason=reason)

        unmatched_rows = conn.execute(
            "SELECT m.snapshot_id, m.item_name FROM menu_items m LEFT JOIN item_mappings im ON LOWER(im.platform_item_name) = LOWER(m.item_name) WHERE im.id IS NULL LIMIT 50"
        ).fetchall()
        for row in unmatched_rows:
            add_issue("unmatched_menu_item", "Menu item has not been mapped to a canonical item yet.",
                      severity="low", snapshot_id=row["snapshot_id"], item_name=row["item_name"])

        stale_cutoff = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
        stale_rows = conn.execute(
            "SELECT id, platform, restaurant, location, collected_at FROM restaurant_snapshots WHERE collected_at < ?",
            (stale_cutoff,),
        ).fetchall()
        for row in stale_rows:
            add_issue("stale_snapshot", "Snapshot is older than 30 days.", severity="medium",
                      snapshot_id=row["id"], platform=row["platform"], restaurant=row["restaurant"],
                      location=row["location"], collected_at=row["collected_at"])

        by_type: defaultdict[str, int] = defaultdict(int)
        by_severity: defaultdict[str, int] = defaultdict(int)
        for finding in issues:
            by_type[finding["issue_type"]] += 1
            category = {"high": "errors", "medium": "warnings", "low": "informational"}.get(
                str(finding["severity"]).casefold(), "informational"
            )
            by_severity[category] += 1

        def affected_values(key: str, *, missing_label: str | None = None) -> list[str]:
            found = {
                str(finding[key]) if finding.get(key) is not None else missing_label
                for finding in issues
                if finding.get(key) is not None or missing_label is not None
            }
            return sorted(value for value in found if value is not None)

        return {
            "status": "warning" if issues else "ok",
            "issue_count": len(issues),
            "issues": issues,
            "total_checks": len(DATA_QUALITY_CHECKS),
            "checks_run": list(DATA_QUALITY_CHECKS),
            "errors": by_severity["errors"],
            "warnings": by_severity["warnings"],
            "informational_findings": by_severity["informational"],
            "issue_breakdown_by_type": dict(sorted(by_type.items())),
            "issue_breakdown_by_severity": dict(sorted(by_severity.items())),
            "affected_restaurants": affected_values("restaurant"),
            "affected_platforms": affected_values("platform"),
            "affected_locations": affected_values("location", missing_label="(missing)"),
            "affected_snapshots": sorted({finding["snapshot_id"] for finding in issues if finding.get("snapshot_id") is not None}),
            "duplicate_classification_counts": dict(sorted(duplicate_classification_counts.items())),
            "duplicate_extra_record_count": sum(duplicate_classification_counts.values()),
        }
    finally:
        conn.close()


def get_overall_health_report() -> dict[str, Any]:
    """Combine data-quality and collection findings without inventing a numeric score."""
    quality = get_data_quality_report()
    collection = get_collection_health_report()
    findings_by_identity: dict[tuple[Any, ...], dict[str, Any]] = {}
    for finding in list(quality["issues"]) + list(collection["issues"]):
        finding_key = (
            finding.get("issue_type", finding.get("type")), finding.get("snapshot_id"),
            finding.get("collection_run_id"),
            str(finding.get("restaurant") or "").casefold(),
            str(finding.get("platform") or "").casefold(),
            str(finding.get("location") or "").casefold(),
            finding.get("normalized_name"),
            finding.get("item_name"), finding.get("fee_type"),
        )
        previous = findings_by_identity.get(finding_key)
        if previous is None:
            findings_by_identity[finding_key] = finding
        else:
            severity_rank = {"low": 0, "info": 0, "informational": 0, "medium": 1, "warning": 1, "high": 2, "error": 2}
            if severity_rank.get(str(finding.get("severity", "info")).casefold(), 0) > severity_rank.get(str(previous.get("severity", "info")).casefold(), 0):
                findings_by_identity[finding_key] = finding
    findings = list(findings_by_identity.values())
    severity_counts = {"errors": 0, "warnings": 0, "informational": 0}
    by_type: defaultdict[str, int] = defaultdict(int)
    for finding in findings:
        severity = str(finding.get("severity", "info")).casefold()
        category = "errors" if severity in {"high", "error"} else "warnings" if severity in {"medium", "warning"} else "informational"
        severity_counts[category] += 1
        by_type[str(finding.get("issue_type", finding.get("type", "unknown")))] += 1

    def affected(key: str, *, missing_label: str | None = None) -> list[str]:
        values = {
            str(finding[key]) if finding.get(key) is not None else missing_label
            for finding in findings if finding.get(key) is not None or missing_label is not None
        }
        return sorted(value for value in values if value is not None)

    status = "unhealthy" if severity_counts["errors"] else "warning" if severity_counts["warnings"] else "healthy"
    return {
        "status": status,
        "total_checks": quality["total_checks"] + collection["total_checks"],
        "errors": severity_counts["errors"],
        "warnings": severity_counts["warnings"],
        "informational_findings": severity_counts["informational"],
        "affected_restaurants": affected("restaurant"),
        "affected_platforms": affected("platform"),
        "affected_locations": affected("location", missing_label="(missing)"),
        "affected_snapshots": sorted({finding["snapshot_id"] for finding in findings if finding.get("snapshot_id") is not None}),
        "issue_breakdown_by_type": dict(sorted(by_type.items())),
        "issue_breakdown_by_severity": severity_counts,
        "health_status_rule": "unhealthy if any errors; otherwise warning if any warnings; otherwise healthy. Informational findings do not lower status.",
        "check_count_definition": "total_checks counts executed rule groups, not rows or findings.",
        "data_quality": quality,
        "collection_health": collection,
        "issues": findings,
    }


if __name__ == "__main__":
    create_database()
    print("Database created successfully.")