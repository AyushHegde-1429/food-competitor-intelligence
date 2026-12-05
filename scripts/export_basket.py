#!/usr/bin/env python3
"""Export Cartly basket comparison data into a validation CSV."""

import argparse
import csv
import os
import sqlite3
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any


CSV_COLUMNS = (
    "basket_id",
    "restaurant",
    "location",
    "address_or_distance",
    "platform",
    "payment_method",
    "collected_at",
    "validated_at",
    "time_of_day",
    "item",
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
    "notes",
)
INCOMPLETE_PLATFORM_NOTE = "incomplete on this platform in Cartly"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export Cartly-side basket values from POST /cart/compare."
    )
    parser.add_argument("--restaurant", required=True)
    parser.add_argument("--country", required=True)
    parser.add_argument("--city", required=True)
    parser.add_argument("--location", required=True)
    parser.add_argument(
        "--item",
        action="append",
        nargs=2,
        metavar=("NAME", "QUANTITY"),
        required=True,
        help="Basket item and positive integer quantity; repeat for each item.",
    )
    parser.add_argument(
        "--db",
        type=Path,
        required=True,
        help="Source SQLite DB. It is copied read-only to a temporary DB.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("validation_basket.csv"),
        help="CSV output path (default: validation_basket.csv).",
    )
    args = parser.parse_args()
    args.items = []
    for name, quantity_text in args.item:
        normalized_name = name.strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            parser.error(f"item quantity must be a positive integer: {quantity_text!r}")
        if not normalized_name:
            parser.error("item names must not be blank")
        if quantity <= 0:
            parser.error(f"item quantity must be positive: {quantity}")
        args.items.append({"name": normalized_name, "quantity": quantity})
    return args


def copy_source_database(source: Path, destination: Path) -> None:
    if not source.is_file():
        raise FileNotFoundError(f"database does not exist: {source}")
    source_uri = source.resolve().as_uri() + "?mode=ro"
    with sqlite3.connect(source_uri, uri=True) as source_connection:
        with sqlite3.connect(destination) as destination_connection:
            source_connection.backup(destination_connection)


def export_rows(response: dict[str, Any], basket_id: str) -> list[dict[str, Any]]:
    context_location = " / ".join(
        (response["country"], response["city"], response["location"])
    )
    rows = []
    for platform in response["platforms"]:
        if len(platform["items"]) != len(response["items"]):
            raise ValueError(
                f"{platform['platform']} returned a different number of item results "
                "than the requested basket"
            )
        platform_incomplete = any(
            result["matched_name"] is None for result in platform["items"]
        )
        for requested, result in zip(
            response["items"], platform["items"], strict=True
        ):
            matched_name = result["matched_name"]
            if matched_name is None:
                note = "Not found in Cartly menu"
            elif matched_name != requested["name"]:
                note = f"Matched as {matched_name}"
            else:
                note = ""
            if platform_incomplete:
                note = "; ".join(
                    part for part in (note, INCOMPLETE_PLATFORM_NOTE) if part
                )
            rows.append(
                {
                    "basket_id": basket_id,
                    "restaurant": response["restaurant"],
                    "location": context_location,
                    "address_or_distance": "",
                    "platform": platform["platform"],
                    "payment_method": "",
                    "collected_at": platform["collected_at"] or "",
                    "validated_at": "",
                    "time_of_day": "",
                    "item": requested["name"],
                    "quantity": result["quantity"],
                    "cartly_unit_price": (
                        "" if result["unit_price"] is None else result["unit_price"]
                    ),
                    "app_unit_price": "",
                    "cartly_subtotal": (
                        ""
                        if platform_incomplete or platform["item_subtotal"] is None
                        else platform["item_subtotal"]
                    ),
                    "app_subtotal": "",
                    "app_pre_discount_subtotal": "",
                    "cartly_service_fee_estimate": (
                        ""
                        if platform_incomplete
                        or platform["service_fee_estimate"] is None
                        else platform["service_fee_estimate"]
                    ),
                    "app_service_fee": "",
                    "app_delivery_fee": "",
                    "app_discount": "",
                    "app_tax": "",
                    "cash_handling_fee_shown": "",
                    "app_total": "",
                    "notes": note,
                }
            )
    return rows


def run_export(args: argparse.Namespace) -> None:
    with tempfile.TemporaryDirectory(prefix="cartly-validation-") as temp_dir:
        temporary_db = Path(temp_dir) / "comparison.sqlite"
        copy_source_database(args.db, temporary_db)
        os.environ["CARTLY_DB_PATH"] = str(temporary_db)
        project_root = str(Path(__file__).resolve().parents[1])
        if project_root not in sys.path:
            sys.path.insert(0, project_root)

        from fastapi.testclient import TestClient

        from api import app

        payload = {
            "restaurant": args.restaurant,
            "country": args.country,
            "city": args.city,
            "location": args.location,
            "items": args.items,
        }
        with TestClient(app) as client:
            response = client.post("/cart/compare", json=payload)
        response.raise_for_status()
        rows = export_rows(response.json(), str(uuid.uuid4()))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("w", newline="", encoding="utf-8") as output_file:
            writer = csv.DictWriter(output_file, fieldnames=CSV_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)


def main() -> int:
    args = parse_args()
    try:
        run_export(args)
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"basket export failed: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote Cartly basket rows to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
