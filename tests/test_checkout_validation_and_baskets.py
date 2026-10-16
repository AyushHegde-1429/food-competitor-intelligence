import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

import api
import database


class CheckoutValidationAndBasketTests(unittest.TestCase):
    def setUp(self):
        self.original_database_path = database.DB_NAME
        self.temp_dir = tempfile.TemporaryDirectory()
        database.DB_NAME = os.path.join(self.temp_dir.name, "checkout.sqlite")
        database.create_database()
        self.restaurant = "Validation Cafe"
        self.country = "UAE"
        self.city = "Dubai"
        self.location = "Marina"
        self.now = datetime.now(timezone.utc)

    def tearDown(self):
        database.DB_NAME = self.original_database_path
        self.temp_dir.cleanup()

    def _save_snapshot(
        self, *, platform, prices, collected_at=None, delivery_fee=5, service_fee=2,
        discount=0,
    ):
        requested_items = [{"name": name, "price_aed": price} for name, price, _ in prices]
        menu_items = [
            {"name": name, "price_aed": price, "available": available}
            for name, price, available in prices
        ]
        return database.save_data({
            "platform": platform,
            "country": self.country,
            "city": self.city,
            "restaurant": self.restaurant,
            "location": self.location,
            "rating": 4.5,
            "delivery_fee_aed": delivery_fee,
            "service_fee_aed": service_fee,
            "discount_aed": discount,
            "eta_minutes": "20 mins",
            "collected_at": collected_at or self.now.isoformat(),
            "items": requested_items,
            "menu_items": menu_items,
        })

    def _seed_two_platforms(self, *, prices_a=10, prices_b=12, collected_at=None, fees=True):
        fee_value = 5 if fees else None
        service_value = 2 if fees else None
        self._save_snapshot(
            platform="Talabat",
            prices=[("Burger", prices_a, True), ("Other Menu Item", 4, True)],
            collected_at=collected_at, delivery_fee=fee_value, service_fee=service_value,
        )
        self._save_snapshot(
            platform="Noon Food",
            prices=[("Burger", prices_b, True), ("Other Menu Item", 4, True)],
            collected_at=collected_at, delivery_fee=fee_value, service_fee=service_value,
        )

    def _record_validation(self, *, platform, known=20, actual=20, timestamp=None):
        return database.record_checkout_validation(
            restaurant=self.restaurant, country=self.country, city=self.city,
            location=self.location, platform=platform,
            requested_items=[{"name": "Burger", "quantity": 1}],
            cartly_known_total=known, actual_checkout_total=actual,
            checkout_timestamp=timestamp or self.now.isoformat(),
            cartly_components={"item_subtotal": 10, "delivery_fee": 5, "service_fee": 2, "discount": 0},
            actual_components={"item_subtotal": 10, "delivery_fee": 6, "service_fee": 2, "discount": 0},
        )

    def test_no_real_checkout_validation_yet_returns_empty_metrics(self):
        summary = database.get_checkout_validation_summary()
        self.assertEqual(summary["status"], "no_real_checkout_validations_yet")
        self.assertEqual(summary["message"], "no real checkout validations yet")
        self.assertEqual(summary["real_checkout_validation_count"], 0)
        self.assertEqual(summary["validated_basket_count"], 0)
        self.assertIsNone(summary["exact_match_rate"])
        self.assertIsNone(summary["average_absolute_error"])

    def test_checkout_validation_calculates_error_direction_and_aggregates(self):
        exact = self._record_validation(platform="Talabat", known=100, actual=100)
        within_one = self._record_validation(platform="Talabat", known=100, actual=100.5)
        within_five = self._record_validation(platform="Noon Food", known=105, actual=100)
        over_five = self._record_validation(platform="Noon Food", known=100, actual=106)
        unable = database.record_checkout_validation(
            restaurant=self.restaurant, country=self.country, city=self.city, location=self.location,
            platform="Talabat", requested_items=[{"name": "Burger", "quantity": 1}],
            cartly_known_total=100, actual_checkout_total=105,
            checkout_timestamp=self.now.isoformat(), cartly_comparison_complete=False,
        )

        self.assertEqual(exact["classification"], "exact")
        self.assertEqual(within_one["classification"], "within_1_percent")
        self.assertAlmostEqual(within_one["percentage_difference"], 0.5 / 100.5 * 100)
        self.assertEqual(within_one["direction"], "underestimated")
        self.assertEqual(within_one["component_differences"]["delivery_fee"]["actual_minus_cartly_cost"], 1)
        self.assertEqual(within_five["classification"], "within_5_percent")
        self.assertEqual(within_five["direction"], "overestimated")
        self.assertEqual(over_five["classification"], "over_5_percent")
        self.assertEqual(unable["classification"], "unable_to_validate")

        summary = database.get_checkout_validation_summary()
        self.assertEqual(summary["status"], "ok")
        self.assertEqual(summary["real_checkout_validation_count"], 5)
        self.assertEqual(summary["validated_basket_count"], 4)
        self.assertEqual(summary["unable_to_validate_count"], 1)
        self.assertEqual(summary["exact_match_rate"], 0.25)
        self.assertEqual(summary["within_1_percent_rate"], 0.5)
        self.assertEqual(summary["within_5_percent_rate"], 0.75)
        self.assertGreater(summary["average_absolute_error"], 0)
        self.assertGreater(summary["median_absolute_error"], 0)
        self.assertEqual({row["platform"] for row in summary["platform_accuracy"]}, {"Noon Food", "Talabat"})
        legacy_summary = database.get_checkout_feedback_summary()
        self.assertEqual(legacy_summary["sample_count"], 0)

    def test_confidence_uses_freshness_unknown_fees_and_completeness(self):
        self._seed_two_platforms()
        for platform in ("Talabat", "Noon Food"):
            for _ in range(database.CHECKOUT_VALIDATION_HIGH_CONFIDENCE_MINIMUM_SAMPLES):
                self._record_validation(platform=platform)

        request = {
            "restaurant": self.restaurant, "country": self.country, "city": self.city,
            "location": self.location, "items": [{"name": "Burger", "quantity": 1}],
        }
        fresh = database.compare_basket(**request)
        self.assertEqual(fresh["trust"]["confidence_level"], "MEDIUM")
        self.assertTrue(fresh["trust"]["checkout_validation_evidence_exists"])
        self.assertIn("tax", fresh["trust"]["unknown_cost_components_by_platform"]["Talabat"])

        stale_time = (self.now - timedelta(days=2)).isoformat()
        conn = database.sqlite3.connect(database.DB_NAME)
        try:
            conn.execute("UPDATE restaurant_snapshots SET collected_at = ?", (stale_time,))
            conn.commit()
        finally:
            conn.close()
        stale = database.compare_basket(**request)
        self.assertEqual(stale["trust"]["confidence_level"], "LOW")
        self.assertTrue(any("snapshot_stale" in platform["confidence_reasons"] for platform in stale["platforms"]))

        self._seed_two_platforms(
            collected_at=self.now.isoformat(), fees=False,
        )
        for platform in ("Talabat", "Noon Food"):
            for _ in range(database.CHECKOUT_VALIDATION_HIGH_CONFIDENCE_MINIMUM_SAMPLES):
                self._record_validation(platform=platform)
        unknown_fees = database.compare_basket(**request)
        self.assertEqual(unknown_fees["trust"]["confidence_level"], "LOW")
        self.assertIn("delivery_fee", unknown_fees["trust"]["unknown_cost_components_by_platform"]["Talabat"])

        incomplete = database.compare_basket(**{
            **request,
            "items": [{"name": "Burger", "quantity": 1}, {"name": "Missing Item", "quantity": 1}],
        })
        self.assertEqual(incomplete["trust"]["confidence_level"], "LOW")
        self.assertTrue(any(not platform["complete"] for platform in incomplete["platforms"]))

    def test_saved_basket_history_detects_platform_price_and_no_change(self):
        self._seed_two_platforms()
        basket_id = database.save_basket(
            basket_name="Lunch", restaurant=self.restaurant, country=self.country,
            city=self.city, location=self.location,
            items=[{"name": "Burger", "quantity": 1}],
        )
        saved = database.get_saved_basket(basket_id=basket_id)
        self.assertEqual(saved["items"], [{"name": "Burger", "quantity": 1}])
        self.assertIsNone(saved["last_comparison"])

        first = database.compare_saved_basket(basket_id=basket_id)
        self.assertEqual(first["status"], "no_previous_comparison")
        self.assertFalse(first["changed"])
        unchanged = database.compare_saved_basket(basket_id=basket_id)
        self.assertEqual(unchanged["status"], "unchanged")
        self.assertFalse(unchanged["changed"])

        self._save_snapshot(
            platform="Talabat", prices=[("Burger", 15, True), ("Other Menu Item", 4, True)],
            collected_at=(self.now + timedelta(minutes=1)).isoformat(),
        )
        changed = database.compare_saved_basket(basket_id=basket_id)
        change_types = {change["type"] for change in changed["changes_detected"]}
        self.assertTrue(changed["changed"])
        self.assertIn("cheapest_platform_changed", change_types)
        self.assertIn("known_total_changed", change_types)
        self.assertIn("savings_changed", change_types)
        self.assertIn("material_item_price_change", change_types)
        saved_after = database.get_saved_basket(basket_id=basket_id)
        self.assertIsNotNone(saved_after["last_compared_at"])
        self.assertIsNotNone(saved_after["last_comparison"])

    def test_saved_basket_change_detects_item_becoming_unavailable(self):
        self._seed_two_platforms()
        basket_id = database.save_basket(
            basket_name="Lunch", restaurant=self.restaurant, country=self.country,
            city=self.city, location=self.location,
            items=[{"name": "Burger", "quantity": 1}],
        )
        database.compare_saved_basket(basket_id=basket_id)
        self._save_snapshot(
            platform="Talabat",
            prices=[("Burger", 10, False), ("Other Menu Item", 4, True)],
            collected_at=(self.now + timedelta(minutes=1)).isoformat(),
        )

        changed = database.compare_saved_basket(basket_id=basket_id)

        self.assertTrue(any(
            change["type"] == "item_became_unavailable" and change["platform"] == "Talabat"
            for change in changed["changes_detected"]
        ))

    def test_checkout_and_basket_api_smoke_with_temporary_database(self):
        self._seed_two_platforms()
        with TestClient(api.app) as client:
            no_validation = client.get("/checkout-validation")
            self.assertEqual(no_validation.status_code, 200)
            self.assertEqual(no_validation.json()["message"], "no real checkout validations yet")

            compare_response = client.post("/cart/compare", json={
                "restaurant": self.restaurant, "country": self.country, "city": self.city,
                "location": self.location, "items": [{"name": "Burger", "quantity": 1}],
            })
            self.assertEqual(compare_response.status_code, 200, compare_response.text)
            self.assertIn("trust", compare_response.json())

            validation_response = client.post("/checkout-validation", json={
                "restaurant": self.restaurant, "country": self.country, "city": self.city,
                "location": self.location, "platform": "Talabat",
                "requested_items": [{"name": "Burger", "quantity": 1}],
                "cartly_known_total": 17, "actual_checkout_total": 18,
                "checkout_timestamp": self.now.isoformat(),
                "cartly_components": {"item_subtotal": 10, "delivery_fee": 5, "service_fee": 2, "discount": 0},
                "actual_components": {"item_subtotal": 10, "delivery_fee": 6, "service_fee": 2, "discount": 0},
            })
            self.assertEqual(validation_response.status_code, 200, validation_response.text)
            self.assertEqual(validation_response.json()["classification"], "over_5_percent")
            self.assertEqual(client.get("/checkout-validation").json()["validated_basket_count"], 1)

            saved_response = client.post("/saved-baskets", json={
                "basket_name": "Lunch", "restaurant": self.restaurant, "country": self.country,
                "city": self.city, "location": self.location,
                "items": [{"name": "Burger", "quantity": 1}],
            })
            self.assertEqual(saved_response.status_code, 200)
            basket_id = saved_response.json()["basket_id"]
            self.assertEqual(client.get(f"/saved-baskets/{basket_id}").status_code, 200)
            first_compare = client.post(f"/saved-baskets/{basket_id}/compare")
            self.assertEqual(first_compare.status_code, 200, first_compare.text)
            self.assertEqual(first_compare.json()["status"], "no_previous_comparison")
            second_compare = client.post(f"/saved-baskets/{basket_id}/compare")
            self.assertEqual(second_compare.status_code, 200, second_compare.text)
            self.assertEqual(second_compare.json()["status"], "unchanged")
            self._save_snapshot(
                platform="Talabat", prices=[("Burger", 15, True), ("Other Menu Item", 4, True)],
                collected_at=(self.now + timedelta(minutes=1)).isoformat(),
            )
            changed = client.post(f"/saved-baskets/{basket_id}/compare")
            self.assertEqual(changed.status_code, 200, changed.text)
            self.assertTrue(changed.json()["changed"])
            self.assertIn(
                "cheapest_platform_changed",
                {item["type"] for item in changed.json()["changes_detected"]},
            )


if __name__ == "__main__":
    unittest.main()
