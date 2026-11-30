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
        self.original_admin_token = os.environ.get("CARTLY_ADMIN_TOKEN")
        self.temp_dir = tempfile.TemporaryDirectory()
        database.DB_NAME = os.path.join(self.temp_dir.name, "checkout.sqlite")
        database.create_database()
        os.environ["CARTLY_ADMIN_TOKEN"] = "test-admin-token"
        self.restaurant = "Validation Cafe"
        self.country = "UAE"
        self.city = "Dubai"
        self.location = "Marina"
        self.now = datetime.now(timezone.utc)

    def tearDown(self):
        database.DB_NAME = self.original_database_path
        if self.original_admin_token is None:
            os.environ.pop("CARTLY_ADMIN_TOKEN", None)
        else:
            os.environ["CARTLY_ADMIN_TOKEN"] = self.original_admin_token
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
        self.assertEqual(fresh["trust"]["confidence_level"], "LOW")
        self.assertTrue(fresh["trust"]["checkout_validation_evidence_exists"])
        self.assertIn("tax", fresh["trust"]["unknown_cost_components_by_platform"]["Talabat"])
        self.assertIn("delivery_fee", fresh["trust"]["unknown_cost_components_by_platform"]["Talabat"])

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
        current_comparison = database.compare_latest(
            restaurant=self.restaurant, item="Burger", country=self.country,
            city=self.city, location=self.location,
        )

        self.assertTrue(any(
            change["type"] == "item_became_unavailable" and change["platform"] == "Talabat"
            for change in changed["changes_detected"]
        ))
        self.assertEqual({row["platform"] for row in current_comparison["results"]}, {"Noon Food"})

    def test_latest_empty_menu_does_not_reuse_historical_priced_menu(self):
        self._seed_two_platforms()
        empty_time = (self.now + timedelta(minutes=1)).isoformat()
        database.save_data({
            "platform": "Talabat", "country": self.country, "city": self.city,
            "restaurant": self.restaurant, "location": self.location, "rating": None,
            "delivery_fee_aed": None, "service_fee_aed": None, "discount_aed": None,
            "eta_minutes": None, "collected_at": empty_time,
            "items": [], "menu_items": [], "store_open": True, "menu_status": "empty",
        })

        result = database.compare_basket(
            restaurant=self.restaurant, country=self.country, city=self.city,
            location=self.location, items=[{"name": "Burger", "quantity": 1}],
        )

        talabat = next(row for row in result["platforms"] if row["platform"] == "Talabat")
        noon = next(row for row in result["platforms"] if row["platform"] == "Noon Food")
        self.assertFalse(talabat["available"])
        self.assertEqual(talabat["snapshot_id"], 3)
        self.assertEqual(talabat["collected_at"], empty_time)
        self.assertEqual(talabat["current_availability"], "empty")
        self.assertTrue(talabat["should_refresh"])
        self.assertTrue(noon["available"])
        comparison = database.compare_latest(
            restaurant=self.restaurant, item="Burger", country=self.country,
            city=self.city, location=self.location,
        )
        self.assertEqual({row["platform"] for row in comparison["results"]}, {"Noon Food"})
        states = {row["platform"]: row for row in comparison["platform_states"]}
        self.assertEqual(states["Talabat"]["current_availability"], "empty")
        self.assertEqual(states["Noon Food"]["current_availability"], "available")
        with TestClient(api.app, headers={"X-Admin-Token": "test-admin-token"}) as client:
            api_comparison = client.get("/compare", params={
                "restaurant": self.restaurant, "item": "Burger", "country": self.country,
                "city": self.city, "location": self.location,
            })
        self.assertEqual(api_comparison.status_code, 200)
        api_states = {row["platform"]: row for row in api_comparison.json()["platform_states"]}
        self.assertEqual(api_states["Talabat"]["current_availability"], "empty")
        menu_comparison = database.compare_menus(
            restaurant=self.restaurant, country=self.country, city=self.city,
            location=self.location,
        )
        talabat_menu = next(row for row in menu_comparison["platforms"] if row["platform"] == "Talabat")
        self.assertFalse(talabat_menu["available"])
        self.assertEqual(talabat_menu["status"], "empty")
        parity = database.compare_menu_parity(
            restaurant=self.restaurant, country=self.country, city=self.city,
            location=self.location,
        )
        talabat_parity = next(row for row in parity["platforms"] if row["platform"] == "Talabat")
        self.assertFalse(talabat_parity["available"])
        self.assertEqual(talabat_parity["status"], "empty")
        history = database.get_menu_price_history(
            restaurant=self.restaurant, platform="Talabat", country=self.country,
            city=self.city, location=self.location, item="Burger",
        )
        self.assertIsNone(history["current_price"])
        self.assertEqual(history["current_availability"], "empty")
        self.assertEqual(history["latest_historical_price"], 10)
        self.assertEqual(history["history"][0]["price"], 10)

        failed_time = (self.now + timedelta(minutes=2)).isoformat()
        database.record_collection_run(
            platform="Noon Food", country=self.country, city=self.city,
            restaurant=self.restaurant, location=self.location,
            started_at=failed_time, completed_at=failed_time, duration_seconds=1,
            status="failed", snapshot_id=None, items_collected=0,
            error_message="parser_error: invalid menu response",
        )
        failed_result = database.compare_basket(
            restaurant=self.restaurant, country=self.country, city=self.city,
            location=self.location, items=[{"name": "Burger", "quantity": 1}],
        )
        noon = next(row for row in failed_result["platforms"] if row["platform"] == "Noon Food")
        self.assertFalse(noon["available"])
        self.assertEqual(noon["current_availability"], "collection_failed")
        self.assertEqual(noon["latest_collection_status"], "failed")
        self.assertEqual(noon["collected_at"], failed_time)
        failed_comparison = database.compare_latest(
            restaurant=self.restaurant, item="Burger", country=self.country,
            city=self.city, location=self.location,
        )
        failed_states = {row["platform"]: row for row in failed_comparison["platform_states"]}
        self.assertEqual(failed_states["Noon Food"]["current_availability"], "collection_failed")
        failed_history = database.get_menu_price_history(
            restaurant=self.restaurant, platform="Noon Food", country=self.country,
            city=self.city, location=self.location, item="Burger",
        )
        self.assertIsNone(failed_history["current_price"])
        self.assertEqual(failed_history["current_availability"], "collection_failed")
        self.assertEqual(failed_history["history"][0]["price"], 12)
        all_unavailable = database.compare_menus(
            restaurant=self.restaurant, country=self.country, city=self.city,
            location=self.location,
        )
        self.assertEqual(all_unavailable["items"], [])
        self.assertEqual(all_unavailable["number_of_platforms_with_data"], 0)
        with TestClient(api.app, headers={"X-Admin-Token": "test-admin-token"}) as client:
            query = {
                "restaurant": self.restaurant, "country": self.country,
                "city": self.city, "location": self.location,
            }
            parity_response = client.get("/menu-parity", params=query)
            self.assertEqual(parity_response.status_code, 200)
            self.assertEqual(
                {row["status"] for row in parity_response.json()["platforms"]},
                {"empty", "collection_failed"},
            )
            intelligence_response = client.get("/menu-intelligence", params=query)
            self.assertEqual(intelligence_response.status_code, 200)
            competitive_response = client.get(
                "/competitive-price", params={**query, "item": "Burger"},
            )
            self.assertEqual(competitive_response.status_code, 200)
            self.assertEqual(
                {row["current_availability"] for row in competitive_response.json()["platforms"]},
                {"empty", "collection_failed"},
            )
            cart_response = client.post("/cart/compare", json={
                **query, "items": [{"name": "Burger", "quantity": 1}],
            })
            self.assertEqual(cart_response.status_code, 200)

    def test_closed_latest_snapshot_cannot_supply_attached_menu_rows(self):
        self._seed_two_platforms()
        closed_time = (self.now + timedelta(minutes=1)).isoformat()
        database.save_data({
            "platform": "Talabat", "country": self.country, "city": self.city,
            "restaurant": self.restaurant, "location": self.location, "rating": None,
            "delivery_fee_aed": None, "service_fee_aed": None, "discount_aed": None,
            "eta_minutes": None, "collected_at": closed_time,
            "items": [{"name": "Burger", "price_aed": 10}],
            "menu_items": [{"name": "Burger", "price_aed": 10, "available": True}],
            "store_open": False, "menu_status": "closed",
        })

        basket = database.compare_basket(
            restaurant=self.restaurant, country=self.country, city=self.city,
            location=self.location, items=[{"name": "Burger", "quantity": 1}],
        )
        talabat = next(row for row in basket["platforms"] if row["platform"] == "Talabat")
        self.assertFalse(talabat["available"])
        self.assertEqual(talabat["current_availability"], "closed")
        self.assertTrue(talabat["should_refresh"])
        self.assertEqual(database.compare_latest(
            restaurant=self.restaurant, item="Burger", country=self.country,
            city=self.city, location=self.location,
        )["results"][0]["platform"], "Noon Food")

    def test_legacy_partial_snapshot_is_not_a_current_menu_price(self):
        snapshot_id = database.conn_execute(
            "INSERT INTO restaurant_snapshots "
            "(platform, country, city, restaurant, location, collected_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("Talabat", self.country, self.city, self.restaurant, self.location, self.now.isoformat()),
        ).lastrowid
        database.conn_execute(
            "INSERT INTO item_prices(snapshot_id, item_name, price_aed) VALUES (?, ?, ?)",
            (snapshot_id, "Burger", 10),
        )

        comparison = database.compare_latest(
            restaurant=self.restaurant, item="Burger", country=self.country,
            city=self.city, location=self.location,
        )
        talabat = next(row for row in comparison["platform_states"] if row["platform"] == "Talabat")

        self.assertEqual(comparison["results"], [])
        self.assertEqual(talabat["current_availability"], "no_usable_items")
        self.assertEqual(talabat["snapshot_id"], snapshot_id)
        menu_comparison = database.compare_menus(
            restaurant=self.restaurant, country=self.country, city=self.city,
            location=self.location,
        )
        self.assertEqual(menu_comparison["items"], [])
        menu_state = next(row for row in menu_comparison["platforms"] if row["platform"] == "Talabat")
        self.assertFalse(menu_state["available"])
        self.assertEqual(menu_state["status"], "no_usable_items")

    def test_current_item_comparison_keeps_cheapest_platform_order(self):
        self._seed_two_platforms(prices_a=14, prices_b=10)

        comparison = database.compare_latest(
            restaurant=self.restaurant, item="Burger", country=self.country,
            city=self.city, location=self.location,
        )

        self.assertEqual(comparison["cheapest_platform"], "Noon Food")
        self.assertEqual([row["price"] for row in comparison["results"]], [10, 14])

    def test_checkout_and_basket_api_smoke_with_temporary_database(self):
        self._seed_two_platforms()
        with TestClient(api.app, headers={"X-Admin-Token": "test-admin-token"}) as client:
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

    def test_cart_compare_estimates_service_fee_and_excludes_delivery_and_cash_fees(self):
        self._seed_two_platforms()
        with TestClient(api.app, headers={"X-Admin-Token": "test-admin-token"}) as client:
            response = client.post("/cart/compare", json={
                "restaurant": self.restaurant, "country": self.country, "city": self.city,
                "location": self.location, "items": [{"name": "Burger", "quantity": 1}],
            })
        self.assertEqual(response.status_code, 200, response.text)
        platforms = {row["platform"]: row for row in response.json()["platforms"]}
        talabat = platforms["Talabat"]
        noon = platforms["Noon Food"]
        for result in (talabat, noon):
            self.assertEqual(result["delivery_fee_status"], "address_dependent")
            self.assertEqual(result["delivery_fee"], 5.0)
            self.assertEqual(
                result["items_plus_service_fee_estimate_basis"],
                "Item subtotal plus unverified service-fee estimate; "
                "excludes delivery, tax, and cash handling fees.",
            )
            self.assertIn("delivery_fee", result["unknown_cost_components"])
            self.assertEqual(
                result["known_total"],
                result["item_subtotal"] + result["service_fee"] - result["discount"],
            )
            self.assertEqual(result["service_fee_basis"]["observed_on"], "2026-11-26")
            self.assertEqual(result["service_fee_basis"]["verification_status"], "unverified")
            self.assertTrue(result["service_fee_basis"]["assumes_prepaid"])
        self.assertEqual(talabat["service_fee_estimate"], 0.90)
        self.assertEqual(noon["service_fee_estimate"], 1.90)
        self.assertEqual(talabat["items_plus_service_fee_estimate"], 10.90)
        self.assertEqual(noon["items_plus_service_fee_estimate"], 13.90)
        self.assertIsNone(talabat["cash_handling_fee"])
        self.assertEqual(noon["cash_handling_fee"], 2.0)
        self.assertIn("cash payments", noon["cash_handling_fee_note"])
        self.assertNotEqual(talabat["known_total"], talabat["item_subtotal"] + talabat["service_fee_estimate"])
        self.assertNotEqual(noon["known_total"], noon["item_subtotal"] + noon["service_fee_estimate"])

    def test_cart_compare_items_plus_service_fee_estimate_is_null_for_incomplete_baskets(self):
        self._seed_two_platforms()
        with TestClient(api.app, headers={"X-Admin-Token": "test-admin-token"}) as client:
            response = client.post("/cart/compare", json={
                "restaurant": self.restaurant, "country": self.country, "city": self.city,
                "location": self.location,
                "items": [
                    {"name": "Burger", "quantity": 1},
                    {"name": "Missing Basket Item", "quantity": 1},
                ],
            })
        self.assertEqual(response.status_code, 200, response.text)
        for result in response.json()["platforms"]:
            self.assertFalse(result["complete"])
            self.assertIsNotNone(result["service_fee_estimate"])
            self.assertIsNone(result["items_plus_service_fee_estimate"])

    def test_cart_compare_items_plus_service_fee_estimate_is_null_when_estimate_is_unavailable(self):
        self._seed_two_platforms()
        with patch("fee_rules.estimate_service_fee", return_value=None):
            with TestClient(api.app, headers={"X-Admin-Token": "test-admin-token"}) as client:
                response = client.post("/cart/compare", json={
                    "restaurant": self.restaurant, "country": self.country, "city": self.city,
                    "location": self.location, "items": [{"name": "Burger", "quantity": 1}],
                })
        self.assertEqual(response.status_code, 200, response.text)
        for result in response.json()["platforms"]:
            self.assertTrue(result["complete"])
            self.assertIsNone(result["service_fee_estimate"])
            self.assertIsNone(result["items_plus_service_fee_estimate"])

    def test_cart_compare_items_plus_service_fee_estimate_rounds_platform_boundaries(self):
        boundary_cases = (
            ("Talabat", 17.99, 18.89),
            ("Talabat", 18.00, 18.90),
            ("Talabat", 52.00, 54.60),
            ("Noon Food", 37.99, 39.89),
            ("Noon Food", 38.00, 39.90),
            ("Noon Food", 52.00, 54.60),
        )
        for index, (platform, subtotal, expected) in enumerate(boundary_cases):
            with self.subTest(platform=platform, subtotal=subtotal):
                collected_at = (self.now + timedelta(seconds=index)).isoformat()
                for current_platform in ("Talabat", "Noon Food"):
                    self._save_snapshot(
                        platform=current_platform,
                        prices=[("Burger", subtotal, True)],
                        collected_at=collected_at,
                    )
                with TestClient(api.app, headers={"X-Admin-Token": "test-admin-token"}) as client:
                    response = client.post("/cart/compare", json={
                        "restaurant": self.restaurant, "country": self.country, "city": self.city,
                        "location": self.location, "items": [{"name": "Burger", "quantity": 1}],
                    })
                self.assertEqual(response.status_code, 200, response.text)
                result = next(
                    row for row in response.json()["platforms"] if row["platform"] == platform
                )
                self.assertEqual(result["item_subtotal"], subtotal)
                self.assertEqual(result["items_plus_service_fee_estimate"], expected)


if __name__ == "__main__":
    unittest.main()
