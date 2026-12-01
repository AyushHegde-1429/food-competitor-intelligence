import json
import sqlite3
import sys
import argparse
from datetime import datetime, timezone
from pathlib import Path

import config
import database as database_module
from collectors import get_collector
from configurations import (
    CONFIGURATION_CATALOG,
    CollectionConfiguration,
    get_configuration,
)
from database import (
    collect_all_configurations,
    create_database,
    save_data,
    record_collection_run,
    sync_canonical_items_from_snapshots,
    validate_collection_data,
)


def _output_filename(configuration: CollectionConfiguration) -> str:
    restaurant_slug = (
        configuration.restaurant.lower()
        .replace(" ", "_")
        .replace("'", "")
    )
    platform_slug = configuration.platform.lower().replace(" ", "_")
    city_slug = configuration.city.lower().replace(" ", "_")
    locations = {
        candidate.location
        for candidate in CONFIGURATION_CATALOG
        if candidate.platform.strip().casefold() == configuration.platform.strip().casefold()
        and candidate.country.strip().casefold() == configuration.country.strip().casefold()
        and candidate.city.strip().casefold() == configuration.city.strip().casefold()
        and candidate.restaurant.strip().casefold() == configuration.restaurant.strip().casefold()
        and candidate.location
    }
    location_suffix = ""
    if len(locations) > 1 and configuration.location:
        location_suffix = "_" + configuration.location.lower().replace(" ", "_")
    return f"{platform_slug}_{restaurant_slug}_{city_slug}{location_suffix}.json"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect FoodLens competitor data")
    parser.add_argument("--platform")
    parser.add_argument("--country")
    parser.add_argument("--city")
    parser.add_argument("--restaurant")
    parser.add_argument("--location")
    parser.add_argument("--all", action="store_true", help="Collect every executable configuration in the catalog")
    parser.add_argument("--evaluate-item-matches", metavar="JSON_FILE", help="Evaluate labeled item pairs from a JSON file")
    parser.add_argument("--production-report", action="store_true", help="Generate a read-only production data validation report")
    parser.add_argument("--production-database", help="SQLite source path for --production-report")
    parser.add_argument("--production-report-output", default="reports/cartly_production_validation.md", help="Markdown output path for --production-report")
    args = parser.parse_args()
    selected = [args.platform, args.country, args.city, args.restaurant]
    if any(value is not None for value in selected) and not all(selected):
        parser.error(
            "--platform, --country, --city, and --restaurant must be provided together"
        )
    if args.location is not None and not all(selected):
        parser.error("--location requires platform, country, city, and restaurant")
    if args.production_report and (args.all or args.evaluate_item_matches or any(selected) or args.location):
        parser.error("--production-report cannot be combined with collection or item-matching commands")
    if not args.production_report and (args.production_database or args.production_report_output != "reports/cartly_production_validation.md"):
        parser.error("--production-database and --production-report-output require --production-report")
    return args


def _selected_configuration(args: argparse.Namespace) -> CollectionConfiguration:
    if all((args.platform, args.country, args.city, args.restaurant)):
        return get_configuration(
            platform=args.platform,
            country=args.country,
            city=args.city,
            restaurant=args.restaurant,
            location=getattr(args, "location", None),
        )
    return config.DEFAULT_CONFIGURATION


def main() -> int:
    args = _parse_args()

    if args.production_report:
        try:
            from production_report import generate_production_validation_report

            result = generate_production_validation_report(
                database_path=args.production_database or database_module.DB_NAME,
                report_path=args.production_report_output,
            )
            print(json.dumps(result, indent=2, ensure_ascii=False))
        except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
            print(f"Production report generation failed: {exc}")
            return 1
        return 0

    create_database()

    if args.evaluate_item_matches:
        try:
            from database import evaluate_labelled_item_pairs

            with open(args.evaluate_item_matches, "r", encoding="utf-8") as file:
                dataset = json.load(file)
            pairs = dataset.get("pairs") if isinstance(dataset, dict) else dataset
            if not isinstance(pairs, list):
                raise ValueError("Evaluation JSON must be a list of labeled pairs or an object with a 'pairs' list")
            print(json.dumps(evaluate_labelled_item_pairs(pairs), indent=2, ensure_ascii=False))
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            print(f"Item matching evaluation failed: {exc}")
            return 1
        return 0

    if args.all:
        results = collect_all_configurations()
        if not results:
            print("No executable configurations were found.")
            return 1
        print(f"Running {len(results)} collection jobs.")
        failed = 0
        for result in results:
            status = result.get("status")
            configuration = result.get("configuration", {})
            restaurant = configuration.get("restaurant", "unknown")
            platform = configuration.get("platform", "unknown")
            location = configuration.get("location")
            print(f"[{status.upper()}] {platform} / {restaurant} / {location or 'n/a'}")
            if status in {"failed", "partial"}:
                failed += 1
        synced_locations: set[tuple[str, str, str, str]] = set()
        for result in results:
            if result.get("status") != "success":
                continue
            configuration = result.get("configuration", {})
            key = (
                configuration.get("restaurant", ""),
                configuration.get("country", ""),
                configuration.get("city", ""),
                configuration.get("location") or "",
            )
            if key in synced_locations or not key[0]:
                continue
            synced_locations.add(key)
            sync_result = sync_canonical_items_from_snapshots(
                restaurant=key[0],
                country=key[1] or None,
                city=key[2] or None,
                location=key[3] or None,
            )
            print(
                f"[MATCHING] {key[0]} / {key[3] or 'n/a'}: "
                f"{sync_result['canonical_items_created']} canonical items, "
                f"{len(sync_result['mappings_created'])} mappings added"
            )
        return 0 if failed == 0 else 1

    try:
        configuration = _selected_configuration(args)
        collector = get_collector(configuration.platform)
        if configuration.url is None:
            raise ValueError("Selected configuration does not have a verified URL")
    except ValueError as exc:
        print(f"Configuration error: {exc}")
        return 1

    print(f"Collecting from {configuration.platform}: {configuration.url}")

    started = datetime.now(timezone.utc)
    started_at = started.isoformat()
    try:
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
        validate_collection_data(data)
    except Exception as exc:
        completed = datetime.now(timezone.utc)
        record_collection_run(
            platform=configuration.platform, country=configuration.country,
            city=configuration.city, restaurant=configuration.restaurant,
            location=configuration.location, started_at=started_at,
            completed_at=completed.isoformat(),
            duration_seconds=(completed - started).total_seconds(),
            status="failed", snapshot_id=None, items_collected=0,
            error_message=str(exc),
        )
        print("\n==============================")
        print("COLLECTION FAILED")
        print("==============================")
        print(exc)
        return 1

    snapshot_id = save_data(data, location=configuration.location)
    quality = database_module.get_snapshot_collection_quality(snapshot_id)
    if quality is None:
        print(f"Could not read saved snapshot {snapshot_id}.")
        return 1
    if quality["valid_item_count"] == 0 and quality["rejected_item_count"] > 0:
        error_message = "Collection produced no valid menu items"
        status = "failed"
    elif quality["completeness_status"] == "partial":
        error_message = quality["completeness_reason"] or "Collection produced a partial menu"
        status = "partial"
        data["menu_status"] = "collection_partial"
    else:
        error_message = None
        status = "success"
    completed = datetime.now(timezone.utc)
    record_collection_run(
        platform=configuration.platform, country=configuration.country,
        city=configuration.city, restaurant=configuration.restaurant,
        location=configuration.location, started_at=started_at,
        completed_at=completed.isoformat(),
        duration_seconds=(completed - started).total_seconds(),
        status=status, snapshot_id=snapshot_id,
        items_collected=quality["valid_item_count"],
        error_message=error_message,
    )
    if status == "failed":
        print("\n==============================")
        print("COLLECTION FAILED")
        print("==============================")
        print(error_message)
        return 1

    heading = "COLLECTION PARTIAL" if status == "partial" else "COLLECTION SUCCESSFUL"
    print("\n==============================")
    print(heading)
    print("==============================")
    print(json.dumps(data, indent=2, ensure_ascii=False))

    output_dir = Path(config.OUTPUT_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / _output_filename(configuration)

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)

    print(f"\nSaved JSON to: {output_path}")
    print("Saved data to SQLite database.")
    return 0 if status == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
