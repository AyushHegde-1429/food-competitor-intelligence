import os
import math
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

import analytics
import api
import database


class AnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.original_database_path = database.DB_NAME
        self.temp_dir = tempfile.TemporaryDirectory()
        database.DB_NAME = os.path.join(self.temp_dir.name, "analytics.sqlite")
        database.create_database()

    def tearDown(self):
        database.DB_NAME = self.original_database_path
        self.temp_dir.cleanup()

    def _save_platform_snapshot(self, platform, items):
        collected_at = "2026-01-01T12:00:00+00:00"
        snapshot_id = database.save_data(
            {
                "platform": platform,
                "country": "UAE",
                "city": "Dubai",
                "restaurant": "Analytics Cafe",
                "location": "Marina",
                "rating": None,
                "delivery_fee_aed": None,
                "service_fee_aed": None,
                "discount_aed": None,
                "eta_minutes": None,
                "collected_at": collected_at,
                "items": [],
                "menu_items": items,
            }
        )
        database.record_collection_run(
            platform=platform,
            country="UAE",
            city="Dubai",
            restaurant="Analytics Cafe",
            location="Marina",
            started_at=collected_at,
            completed_at=collected_at,
            duration_seconds=1,
            status="success",
            snapshot_id=snapshot_id,
            items_collected=len(items),
        )
        return snapshot_id

    def _save_legacy_snapshot(self, platform, items, collected_at):
        return database.save_data(
            {
                "platform": platform,
                "country": "UAE",
                "city": "Dubai",
                "restaurant": "Analytics Cafe",
                "location": "Marina",
                "rating": None,
                "delivery_fee_aed": None,
                "service_fee_aed": None,
                "discount_aed": None,
                "eta_minutes": None,
                "collected_at": collected_at,
                "items": [],
                "menu_items": items,
            }
        )

    def test_exact_normalized_parity_counts_and_unique_union(self):
        result = analytics.calculate_menu_parity(
            ["Burger", "  French   Fries ", "Burger"],
            [" burger ", "Nuggets", "Nuggets"],
        )
        self.assertEqual(
            result,
            {
                "matched_count": 1,
                "union_count": 3,
                "parity_rate": 1 / 3,
                "talabat_only_count": 1,
                "noon_only_count": 1,
            },
        )
        self.assertEqual(analytics.calculate_menu_parity([], [])["parity_rate"], 0)

    def test_parity_uses_basket_eligible_latest_successful_menus(self):
        self._save_platform_snapshot(
            "Talabat",
            [
                {"name": "Burger", "price_aed": 10, "available": True},
                {"name": "Fries", "price_aed": 5, "available": True},
                {"name": "Unavailable", "price_aed": 8, "available": False},
                {"name": "Honey Mustard Dip", "price_aed": 2, "available": True},
            ],
        )
        self._save_platform_snapshot(
            "Noon Food",
            [
                {"name": " burger ", "price_aed": 11, "available": True},
                {"name": "Nuggets", "price_aed": 6, "available": True},
                {"name": "Unknown Price", "price_aed": None, "available": True},
            ],
        )
        result = analytics.get_menu_parity(
            restaurant="Analytics Cafe",
            country="UAE",
            city="Dubai",
            location="Marina",
        )
        self.assertEqual(result["matched_count"], 1)
        self.assertEqual(result["union_count"], 3)
        self.assertEqual(result["talabat_only_count"], 1)
        self.assertEqual(result["noon_only_count"], 1)

        with TestClient(api.app) as client:
            response = client.get(
                "/analytics/parity",
                params={
                    "restaurant": "Analytics Cafe",
                    "country": "UAE",
                    "city": "Dubai",
                    "location": "Marina",
                },
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["parity_rate"], 1 / 3)

    def test_known_coefficient_of_variation_and_extreme_changes(self):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        prices = [10, 12, 8, 20, 20]
        observations = [
            {
                "collected_at": (start + timedelta(days=index)).isoformat(),
                "price": price,
            }
            for index, price in enumerate(prices)
        ]
        result = analytics.calculate_price_volatility(observations)
        self.assertEqual(result["status"], "sufficient")
        self.assertEqual(result["snapshot_count"], 5)
        self.assertAlmostEqual(
            result["coefficient_of_variation"],
            math.sqrt(128 / 5) / 14,
        )
        self.assertEqual(result["minimum_change"]["amount"], -4)
        self.assertEqual(result["maximum_change"]["amount"], 12)

    def test_flat_and_spike_series(self):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)

        def series(prices):
            return [
                {
                    "collected_at": (start + timedelta(days=index)).isoformat(),
                    "price": price,
                }
                for index, price in enumerate(prices)
            ]

        flat = analytics.calculate_price_volatility(series([10, 10, 10, 10, 10]))
        self.assertEqual(flat["coefficient_of_variation"], 0)
        self.assertEqual(flat["minimum_price"], flat["maximum_price"])
        spike = analytics.calculate_price_volatility(series([10, 10, 10, 10, 30]))
        self.assertAlmostEqual(
            spike["coefficient_of_variation"],
            math.sqrt(64) / 14,
        )
        self.assertEqual(spike["maximum_change"]["amount"], 20)

    def test_too_short_or_too_narrow_history_is_insufficient(self):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        short = [
            {
                "collected_at": (start + timedelta(days=index)).isoformat(),
                "price": 10 + index,
            }
            for index in range(4)
        ]
        narrow = [
            {
                "collected_at": (start + timedelta(hours=index * 6)).isoformat(),
                "price": 10 + index,
            }
            for index in range(5)
        ]
        for observations in (short, narrow):
            result = analytics.calculate_price_volatility(observations)
            self.assertEqual(result["status"], "insufficient_history")
            self.assertIsNone(result["coefficient_of_variation"])
            self.assertIsNone(result["minimum_change"])

    def test_no_original_price_column_is_available_for_discount_authenticity(self):
        conn = database.connect_database()
        try:
            for table in ("restaurant_snapshots", "item_prices", "menu_items"):
                columns = {
                    row[1].casefold()
                    for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
                }
                self.assertFalse(any("original" in name for name in columns))
        finally:
            conn.close()

    def test_csv_export_writes_parity_and_volatility_to_requested_directory(self):
        self._save_platform_snapshot(
            "Talabat",
            [{"name": "Burger", "price_aed": 10, "available": True}],
        )
        self._save_platform_snapshot(
            "Noon Food",
            [{"name": "Burger", "price_aed": 12, "available": True}],
        )
        output_dir = Path(self.temp_dir.name) / "reports"
        parity_path, volatility_path = analytics.export_analytics(
            database_path=database.DB_NAME,
            output_dir=output_dir,
        )
        self.assertEqual(parity_path.name, "menu_parity.csv")
        self.assertEqual(volatility_path.name, "price_volatility.csv")
        self.assertIn("matched_count", parity_path.read_text(encoding="utf-8"))
        self.assertIn("insufficient_history", volatility_path.read_text(encoding="utf-8"))

    def test_legacy_snapshots_are_opt_in_and_labeled_in_exports(self):
        linked_snapshot_id = self._save_platform_snapshot(
            "Noon Food",
            [{"name": "Linked item", "price_aed": 10, "available": True}],
        )
        legacy_snapshot_id = self._save_legacy_snapshot(
            "Noon Food",
            [{"name": "Legacy item", "price_aed": 12, "available": True}],
            "2026-01-02T12:00:00+00:00",
        )
        conn = database.connect_database()
        try:
            normal = analytics._latest_successful_snapshot_ids(conn)
            including_legacy = analytics._latest_successful_snapshot_ids(
                conn, include_legacy=True
            )
            identity = ("Analytics Cafe", "UAE", "Dubai", "Marina")
            self.assertEqual(normal[identity]["Noon Food"], linked_snapshot_id)
            self.assertEqual(
                including_legacy[identity]["Noon Food"], legacy_snapshot_id
            )
            self.assertEqual(len(analytics._export_volatility(conn)), 1)
            self.assertEqual(
                len(analytics._export_volatility(conn, include_legacy=True)), 2
            )
        finally:
            conn.close()

        output_dir = Path(self.temp_dir.name) / "legacy-reports"
        parity_path, volatility_path = analytics.export_analytics(
            database_path=database.DB_NAME,
            output_dir=output_dir,
            include_legacy=True,
        )
        self.assertEqual(parity_path.name, "menu_parity_including_legacy.csv")
        self.assertEqual(
            volatility_path.name, "price_volatility_including_legacy.csv"
        )
        for path in (parity_path, volatility_path):
            self.assertIn(
                "includes legacy snapshots without run records",
                path.read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
