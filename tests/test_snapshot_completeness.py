import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone

import api
import database
from configurations import CONFIGURATION_CATALOG, is_executable
from fastapi.testclient import TestClient


class SnapshotCompletenessTests(unittest.TestCase):
    def setUp(self):
        self.original_database_path = database.DB_NAME
        self.temp_dir = tempfile.TemporaryDirectory()
        database.DB_NAME = os.path.join(self.temp_dir.name, "completeness.sqlite")
        database.create_database()

    def tearDown(self):
        database.DB_NAME = self.original_database_path
        self.temp_dir.cleanup()

    def _save(self, restaurant, ids, *, invalid_item=None):
        collected_at = datetime.now(timezone.utc).isoformat()
        menu_items = [
            {
                "name": f"Item {item_id}",
                "price_aed": 10,
                "available": True,
                "platform_item_id": item_id,
            }
            for item_id in ids
        ]
        if invalid_item is not None:
            menu_items.append(invalid_item)
        return database.save_data({
            "platform": "Talabat",
            "country": "UAE",
            "city": "Dubai",
            "restaurant": restaurant,
            "location": "Test Location",
            "rating": None,
            "delivery_fee_aed": None,
            "service_fee_aed": None,
            "discount_aed": None,
            "eta_minutes": None,
            "collected_at": collected_at,
            "store_open": True,
            "menu_status": "available",
            "items": [],
            "menu_items": menu_items,
        })

    def test_exactly_twenty_percent_drop_is_complete_but_greater_drop_is_partial(self):
        self._save("Exactly 20 Cafe", ["a", "b", "c", "d", "e"])
        exactly_20_id = self._save("Exactly 20 Cafe", ["a", "b", "c", "d"])
        self._save("Over 20 Cafe", ["a", "b", "c", "d", "e"])
        over_20_id = self._save("Over 20 Cafe", ["a", "b", "c"])

        conn = sqlite3.connect(database.DB_NAME)
        try:
            exact = conn.execute(
                "SELECT completeness_status, name_retention_ratio FROM restaurant_snapshots WHERE id = ?",
                (exactly_20_id,),
            ).fetchone()
            over = conn.execute(
                "SELECT completeness_status, name_retention_ratio FROM restaurant_snapshots WHERE id = ?",
                (over_20_id,),
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(exact, ("complete", 0.8))
        self.assertEqual(over, ("partial", 0.6))

    def test_completeness_baseline_is_isolated_by_restaurant_identity(self):
        self._save("Baseline Cafe", ["a", "b", "c", "d", "e"])
        other_id = self._save("Different Cafe", ["x", "y"])

        conn = sqlite3.connect(database.DB_NAME)
        try:
            row = conn.execute(
                "SELECT completeness_status, compared_to_snapshot_id, name_retention_ratio "
                "FROM restaurant_snapshots WHERE id = ?",
                (other_id,),
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(row, ("complete", None, None))

    def test_completeness_migration_marks_legacy_nulls_unknown_and_is_idempotent(self):
        snapshot_id = self._save("Migration Cafe", ["item-1"])
        conn = sqlite3.connect(database.DB_NAME)
        try:
            conn.execute(
                "UPDATE restaurant_snapshots SET completeness_status = NULL WHERE id = ?",
                (snapshot_id,),
            )
            conn.commit()
        finally:
            conn.close()

        database.create_database()
        database.create_database()
        conn = sqlite3.connect(database.DB_NAME)
        try:
            row = conn.execute(
                "SELECT completeness_status FROM restaurant_snapshots WHERE id = ?",
                (snapshot_id,),
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(row, ("unknown",))

    def test_invalid_item_is_rejected_without_discarding_valid_rows_and_partial_menu_is_safe(self):
        configuration = next(
            item for item in CONFIGURATION_CATALOG
            if item.restaurant == "Wagamama"
            and item.platform == "Talabat"
            and is_executable(item)
        )
        snapshot_id = database.save_data({
            "platform": configuration.platform,
            "country": configuration.country,
            "city": configuration.city,
            "restaurant": configuration.restaurant,
            "location": configuration.location,
            "rating": None,
            "delivery_fee_aed": None,
            "service_fee_aed": None,
            "discount_aed": None,
            "eta_minutes": None,
            "collected_at": datetime.now(timezone.utc).isoformat(),
            "store_open": True,
            "menu_status": "available",
            "items": [],
            "menu_items": [
                {
                    "name": "Valid Bowl",
                    "price_aed": 20,
                    "available": True,
                    "platform_item_id": "valid-1",
                },
                {
                    "name": "Malformed Bowl",
                    "price_aed": "around AED 20",
                    "available": True,
                    "platform_item_id": "invalid-1",
                },
            ],
        })
        database.record_collection_run(
            platform=configuration.platform,
            country=configuration.country,
            city=configuration.city,
            restaurant=configuration.restaurant,
            location=configuration.location,
            started_at=datetime.now(timezone.utc).isoformat(),
            completed_at=datetime.now(timezone.utc).isoformat(),
            duration_seconds=1,
            status="partial",
            snapshot_id=snapshot_id,
            items_collected=1,
            error_message="rejected_invalid_prices:1",
        )

        quality = database.get_snapshot_collection_quality(snapshot_id)
        self.assertEqual(quality["valid_item_count"], 1)
        self.assertEqual(quality["rejected_item_count"], 1)
        self.assertEqual(quality["menu_status"], "collection_partial")
        conn = sqlite3.connect(database.DB_NAME)
        try:
            rejected = conn.execute(
                "SELECT source_index, platform_item_id, name, raw_price, reason "
                "FROM rejected_menu_items WHERE snapshot_id = ?",
                (snapshot_id,),
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(rejected, (1, "invalid-1", "Malformed Bowl", "around AED 20", "invalid_price"))

        with TestClient(api.app) as client:
            response = client.get(
                "/menu",
                params={
                    "restaurant": configuration.restaurant,
                    "location": configuration.location,
                    "platform": configuration.platform,
                    "country": configuration.country,
                    "city": configuration.city,
                },
            )
        self.assertEqual(response.status_code, 200, response.text)
        platform = response.json()["platforms"][0]
        self.assertEqual(platform["status"], "collection_partial")
        self.assertFalse(platform["available"])
        self.assertEqual([item["name"] for item in platform["items"]], ["Valid Bowl"])

        comparison = database.compare_basket(
            restaurant=configuration.restaurant,
            country=configuration.country,
            city=configuration.city,
            location=configuration.location,
            items=[{"name": "Valid Bowl", "quantity": 1}],
        )
        result = next(
            row for row in comparison["platforms"]
            if row["platform"] == configuration.platform
        )
        self.assertFalse(result["available"])
        self.assertFalse(result["complete"])
        self.assertEqual(result["current_availability"], "collection_partial")

    def test_null_price_is_not_rejected(self):
        snapshot_id = self._save(
            "Unknown Price Cafe",
            [],
            invalid_item={
                "name": "Unpriced Item",
                "price_aed": None,
                "available": True,
                "platform_item_id": "unknown-price",
            },
        )
        quality = database.get_snapshot_collection_quality(snapshot_id)
        self.assertEqual(quality["valid_item_count"], 1)
        self.assertEqual(quality["rejected_item_count"], 0)
        self.assertEqual(quality["completeness_status"], "complete")

    def test_all_invalid_menu_is_saved_as_rejected_but_has_no_valid_rows(self):
        snapshot_id = self._save(
            "All Invalid Cafe",
            [],
            invalid_item={
                "name": "Bad Item",
                "price_aed": -1,
                "available": True,
                "platform_item_id": "bad-item",
            },
        )
        quality = database.get_snapshot_collection_quality(snapshot_id)
        self.assertEqual(quality["valid_item_count"], 0)
        self.assertEqual(quality["rejected_item_count"], 1)
        self.assertEqual(quality["menu_status"], "collection_partial")
