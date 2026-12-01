import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

import api
import database
from configurations import CONFIGURATION_CATALOG, is_executable
from fastapi.testclient import TestClient


class DistinctItemReaderTests(unittest.TestCase):
    def setUp(self):
        self.original_database_path = database.DB_NAME
        self.temp_dir = tempfile.TemporaryDirectory()
        database.DB_NAME = os.path.join(self.temp_dir.name, "distinct-items.sqlite")
        database.create_database()

    def tearDown(self):
        database.DB_NAME = self.original_database_path
        self.temp_dir.cleanup()

    def _save(self, *, platform, restaurant, items, collected_at=None):
        return database.save_data({
            "platform": platform,
            "country": "UAE",
            "city": "Dubai",
            "restaurant": restaurant,
            "location": "Test Location",
            "rating": None,
            "delivery_fee_aed": None,
            "service_fee_aed": None,
            "discount_aed": None,
            "eta_minutes": None,
            "collected_at": collected_at or datetime.now(timezone.utc).isoformat(),
            "store_open": True,
            "menu_status": "available",
            "items": [],
            "menu_items": items,
        })

    def _add_legacy_duplicate(self, snapshot_id, *, item_id, name, category):
        conn = sqlite3.connect(database.DB_NAME)
        try:
            cursor = conn.execute(
                """
                INSERT INTO menu_items (
                    snapshot_id, item_name, price_aed, category, available, platform_item_id
                ) VALUES (?, ?, ?, ?, 1, ?)
                """,
                (snapshot_id, name, 12, category, item_id),
            )
            conn.execute(
                "INSERT INTO menu_item_categories (menu_item_id, label) VALUES (?, ?)",
                (cursor.lastrowid, category),
            )
            conn.commit()
        finally:
            conn.close()

    def test_collection_health_and_quality_counts_use_distinct_items(self):
        earlier = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        later = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        first_id = self._save(
            platform="Test Platform",
            restaurant="Distinct Count Cafe",
            collected_at=earlier,
            items=[
                {"name": "Burger", "price_aed": 12, "platform_item_id": "burger"},
                {"name": "Fries", "price_aed": 8, "platform_item_id": "fries"},
            ],
        )
        self._add_legacy_duplicate(
            first_id, item_id="burger", name="Burger", category="Meals",
        )
        self._add_legacy_duplicate(
            first_id, item_id="burger", name="Burger", category="Offers",
        )
        self._add_legacy_duplicate(
            first_id, item_id="fries", name="Fries", category="Sides",
        )
        current_id = self._save(
            platform="Test Platform",
            restaurant="Distinct Count Cafe",
            collected_at=later,
            items=[
                {"name": "Burger", "price_aed": 12, "platform_item_id": "burger"},
                {"name": "Fries", "price_aed": 8, "platform_item_id": "fries"},
            ],
        )

        health = database.get_collection_health_report(restaurant="Distinct Count Cafe")
        target = next(
            row for row in health["per_target"]
            if row["platform"] == "Test Platform"
            and row["restaurant"] == "Distinct Count Cafe"
        )
        self.assertEqual(target["latest_menu_item_count"], 2)
        self.assertFalse(any(
            row["snapshot_id"] == current_id
            and row["restaurant"] == "Distinct Count Cafe"
            for row in health["item_count_drops"]
        ))

        quality = database.get_data_quality_report()
        self.assertFalse(any(
            issue["issue_type"] == "extreme_item_count_change"
            and issue["snapshot_id"] == current_id
            and issue["restaurant"] == "Distinct Count Cafe"
            for issue in quality["issues"]
        ))

    def test_category_coverage_counts_distinct_ids_and_ignores_promotional_labels(self):
        talabat_id = self._save(
            platform="Talabat",
            restaurant="Category Coverage Cafe",
            items=[
                {
                    "name": "Shared Dish", "price_aed": 12,
                    "platform_item_id": "dish-main", "category": "Offers",
                },
                {
                    "name": "Shared Dish", "price_aed": 12,
                    "platform_item_id": "dish-side", "category": "Sides",
                },
            ],
        )
        conn = sqlite3.connect(database.DB_NAME)
        try:
            menu_item_id = conn.execute(
                "SELECT id FROM menu_items WHERE snapshot_id = ? AND platform_item_id = ?",
                (talabat_id, "dish-main"),
            ).fetchone()[0]
            conn.execute(
                "UPDATE menu_items SET category = ? WHERE id = ?",
                ("Mains", menu_item_id),
            )
            conn.execute(
                "INSERT INTO menu_item_categories (menu_item_id, label) VALUES (?, ?)",
                (menu_item_id, "Mains"),
            )
            conn.commit()
        finally:
            conn.close()
        self._add_legacy_duplicate(
            talabat_id, item_id="dish-main", name="Shared Dish", category="Mains",
        )
        self._add_legacy_duplicate(
            talabat_id, item_id="dish-main", name="Shared Dish", category="Offers",
        )
        self._save(
            platform="Noon Food",
            restaurant="Category Coverage Cafe",
            items=[{
                "name": "Shared Dish", "price_aed": 13,
                "platform_item_id": "noon-dish", "category": "Mains",
            }],
        )

        report = database.get_menu_intelligence(
            restaurant="Category Coverage Cafe",
            country="UAE",
            city="Dubai",
            location="Test Location",
        )
        categories = {
            row["category"]: row
            for row in report["category_comparison"]
        }
        self.assertEqual(categories["Mains"]["Talabat"], 1)
        self.assertEqual(categories["Sides"]["Talabat"], 1)
        self.assertEqual(categories["Mains"]["Noon Food"], 1)
        self.assertNotIn("Offers", categories)

    def test_menu_endpoint_deduplicates_legacy_ids_but_keeps_idless_rows(self):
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
                    "name": "Identified Bowl", "price_aed": 20,
                    "available": True, "platform_item_id": "bowl-id",
                },
                {"name": "Idless Bowl", "price_aed": 15, "available": True},
                {"name": "Idless Bowl", "price_aed": 15, "available": True},
            ],
        })
        self._add_legacy_duplicate(
            snapshot_id, item_id="bowl-id", name="Identified Bowl", category="Meals",
        )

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
        self.assertEqual(
            [item["name"] for item in platform["items"]],
            ["Identified Bowl", "Idless Bowl", "Idless Bowl"],
        )
        self.assertEqual(
            sum(item["platform_item_id"] == "bowl-id" for item in platform["items"]),
            1,
        )
