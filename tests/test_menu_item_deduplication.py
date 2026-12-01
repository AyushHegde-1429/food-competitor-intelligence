import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone

import database


class MenuItemDeduplicationTests(unittest.TestCase):
    def setUp(self):
        self.original_database_path = database.DB_NAME
        self.temp_dir = tempfile.TemporaryDirectory()
        database.DB_NAME = os.path.join(self.temp_dir.name, "deduplication.sqlite")
        database.create_database()

    def tearDown(self):
        database.DB_NAME = self.original_database_path
        self.temp_dir.cleanup()

    def _save(self, menu_items):
        return database.save_data({
            "platform": "Talabat",
            "country": "UAE",
            "city": "Dubai",
            "restaurant": "Deduplication Cafe",
            "location": "Marina",
            "rating": None,
            "delivery_fee_aed": None,
            "service_fee_aed": None,
            "discount_aed": None,
            "eta_minutes": None,
            "collected_at": datetime.now(timezone.utc).isoformat(),
            "items": [],
            "menu_items": menu_items,
        })

    def test_repeated_id_is_saved_once_with_all_categories_and_primary_category(self):
        snapshot_id = self._save([
            {
                "name": "Burger",
                "price_aed": 10,
                "category": "🔥 Picks for you!!!",
                "platform_item_id": "burger-1",
            },
            {
                "name": "Burger",
                "price_aed": 10.0,
                "category": "Meals",
                "platform_item_id": "burger-1",
            },
            {
                "name": "Burger",
                "price_aed": 10,
                "category": "Offers",
                "platform_item_id": "burger-1",
            },
        ])

        conn = sqlite3.connect(database.DB_NAME)
        try:
            menu_rows = conn.execute(
                "SELECT item_name, price_aed, category, platform_item_id FROM menu_items WHERE snapshot_id = ?",
                (snapshot_id,),
            ).fetchall()
            categories = conn.execute(
                """
                SELECT c.label
                FROM menu_item_categories c
                JOIN menu_items m ON m.id = c.menu_item_id
                WHERE m.snapshot_id = ?
                ORDER BY c.label
                """,
                (snapshot_id,),
            ).fetchall()
        finally:
            conn.close()

        self.assertEqual(menu_rows, [("Burger", 10.0, "Meals", "burger-1")])
        self.assertEqual([row[0] for row in categories], [
            "Meals", "Offers", "🔥 Picks for you!!!",
        ])

    def test_distinct_ids_with_same_name_and_null_ids_are_kept_separately(self):
        snapshot_id = self._save([
            {"name": "Wrap", "price_aed": 10, "platform_item_id": "wrap-a"},
            {"name": "Wrap", "price_aed": 12, "platform_item_id": "wrap-b"},
            {"name": "Mystery", "price_aed": 5, "platform_item_id": None},
            {"name": "Mystery", "price_aed": 6, "platform_item_id": None},
        ])

        conn = sqlite3.connect(database.DB_NAME)
        try:
            rows = conn.execute(
                """
                SELECT item_name, price_aed, platform_item_id
                FROM menu_items WHERE snapshot_id = ? ORDER BY id
                """,
                (snapshot_id,),
            ).fetchall()
        finally:
            conn.close()

        self.assertEqual(rows, [
            ("Wrap", 10.0, "wrap-a"),
            ("Wrap", 12.0, "wrap-b"),
            ("Mystery", 5.0, None),
            ("Mystery", 6.0, None),
        ])

    def test_conflicting_prices_reject_all_rows_for_the_source_id(self):
        snapshot_id = self._save([
            {"name": "Conflicted Burger", "price_aed": 10, "category": "Meals", "platform_item_id": "conflict"},
            {"name": "Conflicted Burger", "price_aed": 11, "category": "Offers", "platform_item_id": "conflict"},
            {"name": "Safe Fries", "price_aed": 4, "platform_item_id": "fries"},
        ])

        conn = sqlite3.connect(database.DB_NAME)
        try:
            saved_ids = conn.execute(
                "SELECT platform_item_id FROM menu_items WHERE snapshot_id = ? ORDER BY platform_item_id",
                (snapshot_id,),
            ).fetchall()
            rejected = conn.execute(
                """
                SELECT source_index, platform_item_id, name, raw_price, reason
                FROM rejected_menu_items WHERE snapshot_id = ? ORDER BY source_index
                """,
                (snapshot_id,),
            ).fetchall()
        finally:
            conn.close()

        self.assertEqual(saved_ids, [("fries",)])
        self.assertEqual(rejected, [
            (0, "conflict", "Conflicted Burger", "10", "conflicting_price"),
            (1, "conflict", "Conflicted Burger", "11", "conflicting_price"),
        ])

    def test_migration_backfills_categories_idempotently_without_rewriting_rows(self):
        conn = sqlite3.connect(database.DB_NAME)
        try:
            conn.execute(
                """
                INSERT INTO restaurant_snapshots (
                    platform, country, city, restaurant, location, collected_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                ("Talabat", "UAE", "Dubai", "Legacy Cafe", "Marina", "2026-01-01T00:00:00+00:00"),
            )
            conn.execute(
                "INSERT INTO menu_items (snapshot_id, item_name, price_aed, category) VALUES (1, 'Legacy', 5, 'Sides')"
            )
            conn.commit()
        finally:
            conn.close()

        database.create_database()
        database.create_database()

        conn = sqlite3.connect(database.DB_NAME)
        try:
            menu_count = conn.execute("SELECT COUNT(*) FROM menu_items").fetchone()[0]
            category_rows = conn.execute(
                """
                SELECT c.menu_item_id, c.label
                FROM menu_item_categories c
                JOIN menu_items m ON m.id = c.menu_item_id
                """
            ).fetchall()
        finally:
            conn.close()

        self.assertEqual(menu_count, 1)
        self.assertEqual(category_rows, [(1, "Sides")])


if __name__ == "__main__":
    unittest.main()
