import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import database
import main


class LocationIsolationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database.DB_NAME = os.path.join(self.temp_dir.name, "locations.db")
        database.create_database()
        self.restaurant = "Location Isolation Test"
        self.locations = (
            "Dubai Silicon Oasis",
            "Deira",
            "Al Karama",
        )
        collected_at = datetime.now(timezone.utc).isoformat()
        self.snapshot_ids = {}
        for location_index, location in enumerate(self.locations):
            for platform_index, platform in enumerate(("Talabat", "Noon Food")):
                snapshot_id = database.save_data({
                    "platform": platform,
                    "country": "UAE",
                    "city": "Dubai",
                    "restaurant": self.restaurant,
                    "location": location,
                    "rating": 4.0,
                    "delivery_fee_aed": None,
                    "service_fee_aed": None,
                    "discount_aed": None,
                    "eta_minutes": None,
                    "collected_at": collected_at,
                    "items": [{"name": "Test Burger", "price_aed": 10 + location_index * 10 + platform_index}],
                    "menu_items": [{
                        "name": "Test Burger",
                        "price_aed": 10 + location_index * 10 + platform_index,
                        "category": "Burgers",
                        "available": True,
                        "platform_item_id": None,
                    }],
                }, location=location)
                self.snapshot_ids[(location, platform)] = snapshot_id

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_all_analysis_paths_are_location_isolated(self):
        requested_location = "Dubai Silicon Oasis"

        menu = database.compare_menus(
            restaurant=self.restaurant,
            country="UAE",
            city="Dubai",
            location=requested_location,
        )
        self.assertEqual({row["location"] for row in menu["platforms"]}, {requested_location})
        self.assertEqual(menu["items"][0]["prices"], {"Noon Food": 11.0, "Talabat": 10.0})

        basket = database.compare_basket(
            restaurant=self.restaurant,
            country="UAE",
            city="Dubai",
            location=requested_location,
            items=[{"name": "Test Burger", "quantity": 1}],
        )
        available_basket_rows = [row for row in basket["platforms"] if row["available"]]
        self.assertEqual({row["snapshot_location"] for row in available_basket_rows}, {requested_location})
        self.assertEqual({row["item_subtotal"] for row in available_basket_rows}, {10.0, 11.0})

        history = database.get_menu_price_history(
            restaurant=self.restaurant,
            platform="Talabat",
            country="UAE",
            city="Dubai",
            location=requested_location,
            item="Test Burger",
        )
        self.assertEqual(history["location"], requested_location)
        self.assertEqual(history["history"][0]["price"], 10.0)
        self.assertEqual(history["observation_count"], 1)

        market = database.get_market_analysis(
            restaurant=self.restaurant,
            country="UAE",
            city="Dubai",
            location=requested_location,
        )
        self.assertEqual(market["data_scope"]["locations_included"], [requested_location])
        self.assertEqual(market["data_scope"]["comparable_item_count"], 1)

        parity = database.get_restaurant_parity(
            restaurant=self.restaurant,
            country="UAE",
            city="Dubai",
            location=requested_location,
        )
        self.assertEqual(parity["summary"]["platform_count"], 2)
        self.assertEqual(len(parity["price_mismatches"]), 1)
        self.assertEqual(
            {parity["price_mismatches"][0]["reference_price"], parity["price_mismatches"][0]["other_price"]},
            {10.0, 11.0},
        )

    def test_size_and_quantity_tokens_do_not_merge(self):
        self.assertNotEqual(
            database.normalize_item_name("Chicken Burger Small"),
            database.normalize_item_name("Chicken Burger Large"),
        )
        self.assertNotEqual(
            database.normalize_item_name("Chicken Wings 2 pcs"),
            database.normalize_item_name("Chicken Wings 4 pcs"),
        )

    def test_similar_location_name_does_not_match_requested_location(self):
        for platform in ("Talabat", "Noon Food"):
            database.save_data({
                "platform": platform, "country": "UAE", "city": "Dubai",
                "restaurant": self.restaurant, "location": "New Marina", "rating": None,
                "delivery_fee_aed": None, "service_fee_aed": None, "discount_aed": None,
                "eta_minutes": None, "collected_at": datetime.now(timezone.utc).isoformat(),
                "items": [{"name": "Test Burger", "price_aed": 1}],
                "menu_items": [{"name": "Test Burger", "price_aed": 1, "available": True}],
            })

        result = database.compare_basket(
            restaurant=self.restaurant, country="UAE", city="Dubai", location="Marina",
            items=[{"name": "Test Burger", "quantity": 1}],
        )

        self.assertFalse(any(platform["available"] for platform in result["platforms"]))
        comparison = database.compare_latest(
            restaurant=self.restaurant, item="Test Burger", country="UAE", city="Dubai",
            location="Marina",
        )
        self.assertEqual(comparison["results"], [])
        self.assertEqual(comparison["status"], "current_item_unavailable")
        self.assertEqual(database.compare_latest(
            restaurant=self.restaurant, item="Test Burger", country="UAE", city="Dubai",
        )["status"], "market_and_location_required")
        menu_comparison = database.compare_menus(
            restaurant=self.restaurant, country="UAE", city="Dubai", location="Marina",
        )
        self.assertEqual(menu_comparison["number_of_platforms_with_data"], 0)
        self.assertEqual({platform["status"] for platform in menu_comparison["platforms"]}, {"no_data"})

    def test_restaurant_parity_does_not_reuse_menu_after_failed_latest_run(self):
        prior_time = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        database.save_data({
            "platform": "Talabat", "country": "UAE", "city": "Dubai",
            "restaurant": self.restaurant, "location": "Dubai Silicon Oasis",
            "rating": None, "delivery_fee_aed": None, "service_fee_aed": None,
            "discount_aed": None, "eta_minutes": None, "collected_at": prior_time,
            "items": [{"name": "Test Burger", "price_aed": 5}],
            "menu_items": [{"name": "Test Burger", "price_aed": 5, "available": True}],
        })
        failed_at = datetime.now(timezone.utc).isoformat()
        database.record_collection_run(
            platform="Talabat", country="UAE", city="Dubai", restaurant=self.restaurant,
            location="Dubai Silicon Oasis", started_at=failed_at, completed_at=failed_at,
            duration_seconds=1, status="failed", snapshot_id=None, items_collected=0,
            error_message="timeout",
        )

        parity = database.get_restaurant_parity(
            restaurant=self.restaurant, country="UAE", city="Dubai",
            location="Dubai Silicon Oasis",
        )

        states = {row["platform"]: row for row in parity["platform_states"]}
        self.assertEqual(states["Talabat"]["current_availability"], "collection_failed")
        self.assertFalse(states["Talabat"]["available"])
        self.assertNotIn("Talabat", parity["platforms"])
        self.assertEqual(parity["summary"]["platform_count"], 1)
        self.assertTrue(any(row["platform"] == "Talabat" for row in parity["price_changes"]))

    def test_restaurant_parity_history_matches_location_components(self):
        for collected_at, price in (
            ("2026-10-14T12:00:00+00:00", 20),
            ("2026-10-15T12:00:00+00:00", 18),
            ("2026-10-16T12:00:00+00:00", 0),
        ):
            database.save_data({
                "platform": "Talabat", "country": "UAE", "city": "Dubai",
                "restaurant": "Component Parity Cafe", "location": "Marina, Dubai",
                "rating": None, "delivery_fee_aed": None, "service_fee_aed": None,
                "discount_aed": None, "eta_minutes": None, "collected_at": collected_at,
                "items": [{"name": "Burger", "price_aed": price}],
                "menu_items": [{"name": "Burger", "price_aed": price, "available": True}],
            })

        parity = database.get_restaurant_parity(
            restaurant="Component Parity Cafe", country="UAE", city="Dubai", location="Marina",
        )

        self.assertEqual(parity["summary"]["price_change_count"], 1)
        self.assertEqual(parity["price_changes"][0]["previous_price"], 20)
        self.assertEqual(parity["price_changes"][0]["current_price"], 18)

    def test_main_all_triggers_canonical_sync(self):
        result = {
            "status": "success",
            "configuration": {
                "platform": "Talabat",
                "restaurant": self.restaurant,
                "country": "UAE",
                "city": "Dubai",
                "location": "Dubai Silicon Oasis",
            },
        }
        with patch("sys.argv", ["main.py", "--all"]), \
                patch.object(main, "create_database"), \
                patch.object(main, "collect_all_configurations", return_value=[result]), \
                patch.object(main, "sync_canonical_items_from_snapshots", create=True) as sync:
            self.assertEqual(main.main(), 0)
        sync.assert_called_once_with(
            restaurant=self.restaurant,
            country="UAE",
            city="Dubai",
            location="Dubai Silicon Oasis",
        )


if __name__ == "__main__":
    unittest.main()
