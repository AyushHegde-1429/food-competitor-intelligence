import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.cors import CORSMiddleware

import api
import database
from configurations import CollectionConfiguration, CONFIGURATION_CATALOG


class FrontendApiTests(unittest.TestCase):
    def setUp(self):
        self.original_database_path = database.DB_NAME
        self.original_admin_token = os.environ.get("CARTLY_ADMIN_TOKEN")
        self.temp_dir = tempfile.TemporaryDirectory()
        database.DB_NAME = os.path.join(self.temp_dir.name, "frontend.sqlite")
        database.create_database()
        os.environ["CARTLY_ADMIN_TOKEN"] = "test-admin-token"
        self.client = TestClient(api.app, headers={"X-Admin-Token": "test-admin-token"})

    def tearDown(self):
        self.client.close()
        database.DB_NAME = self.original_database_path
        if self.original_admin_token is None:
            os.environ.pop("CARTLY_ADMIN_TOKEN", None)
        else:
            os.environ["CARTLY_ADMIN_TOKEN"] = self.original_admin_token
        self.temp_dir.cleanup()

    def _save_menu(
        self, *, platform="Talabat", restaurant="McDonald's", location="Dubai Silicon Oasis",
        city="Dubai", country="UAE", collected_at=None, menu_items=None,
        menu_status="available", store_open=True,
    ):
        return database.save_data({
            "platform": platform, "country": country, "city": city,
            "restaurant": restaurant, "location": location, "rating": None,
            "delivery_fee_aed": None, "service_fee_aed": None, "discount_aed": None,
            "eta_minutes": None, "collected_at": collected_at or datetime.now(timezone.utc).isoformat(),
            "items": [], "menu_items": menu_items or [], "menu_status": menu_status,
            "store_open": store_open,
        })

    def test_cors_parsing_and_safe_defaults(self):
        self.assertTrue(any(middleware.cls is CORSMiddleware for middleware in api.app.user_middleware))
        settings = api._cors_settings(" https://one.example , ,https://two.example  ")
        self.assertEqual(settings["allow_origins"], ["https://one.example", "https://two.example"])
        self.assertTrue(settings["allow_credentials"])
        self.assertEqual(api._cors_settings("")["allow_origins"], [])
        self.assertEqual(api._cors_settings(" , , ")["allow_origins"], [])
        with patch.dict(os.environ, {"CORS_ORIGINS": " https://env.example, https://second.example "}):
            env_settings = api._cors_settings()
        self.assertEqual(env_settings["allow_origins"], ["https://env.example", "https://second.example"])
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CORS_ORIGINS", None)
            default_settings = api._cors_settings()
        self.assertEqual(default_settings["allow_origins"], [])
        self.assertFalse(default_settings["allow_credentials"])

        test_app = FastAPI()
        test_app.add_middleware(CORSMiddleware, **settings)
        with TestClient(test_app) as cors_client:
            response = cors_client.options("/", headers={
                "Origin": "https://two.example", "Access-Control-Request-Method": "GET",
            })
        self.assertEqual(response.headers["access-control-allow-origin"], "https://two.example")

    def test_cart_compare_exposes_partial_capture_item_reasons_and_confidence(self):
        baseline_time = datetime.now(timezone.utc) - timedelta(days=1)
        current_time = datetime.now(timezone.utc)
        self._save_menu(
            collected_at=baseline_time.isoformat(),
            menu_items=[
                {
                    "name": f"Item {item_id}",
                    "price_aed": 10,
                    "available": True,
                    "platform_item_id": item_id,
                }
                for item_id in ("a", "b", "c", "d", "e")
            ],
        )
        snapshot_id = self._save_menu(
            collected_at=current_time.isoformat(),
            menu_items=[
                {
                    "name": f"Item {item_id}",
                    "price_aed": 10,
                    "available": True,
                    "platform_item_id": item_id,
                }
                for item_id in ("a", "b", "c")
            ] + [{
                "name": "Rejected Bowl",
                "price_aed": "around AED 10",
                "available": True,
                "platform_item_id": "rejected-bowl",
            }],
        )
        request = {
            "restaurant": "McDonald's",
            "country": "UAE",
            "city": "Dubai",
            "location": "Dubai Silicon Oasis",
            "items": [
                {"name": "Item a", "quantity": 1},
                {"name": "Rejected Bowl", "quantity": 1},
                {"name": "Not Captured Bowl", "quantity": 1},
            ],
        }

        response = self.client.post("/cart/compare", json=request)

        self.assertEqual(response.status_code, 200, response.text)
        talabat = next(
            row for row in response.json()["platforms"]
            if row["platform"] == "Talabat"
        )
        self.assertEqual(talabat["snapshot_id"], snapshot_id)
        self.assertEqual(talabat["completeness_status"], "partial")
        self.assertEqual(
            {item["requested_name"]: item["reason"] for item in talabat["items"]},
            {
                "Item a": None,
                "Rejected Bowl": "rejected_price",
                "Not Captured Bowl": "not_found_in_incomplete_capture",
            },
        )
        self.assertEqual(
            next(
                item["availability_note"] for item in talabat["items"]
                if item["requested_name"] == "Not Captured Bowl"
            ),
            "Not found in an incomplete capture",
        )
        self.assertIn("snapshot_partial_capture", talabat["confidence_reasons"])
        self.assertEqual(talabat["confidence"], "low")

    def test_write_routes_require_a_configured_admin_token(self):
        feedback = {
            "platform": "Talabat",
            "restaurant": "Token Cafe",
            "location": "Marina",
            "cartly_known_total": 20,
            "actual_checkout_total": 22,
        }
        with patch.dict(os.environ, {"CARTLY_ADMIN_TOKEN": ""}):
            disabled = self.client.post("/checkout-feedback", json=feedback)
            compare = self.client.post("/cart/compare", json={
                "restaurant": "Token Cafe", "country": "UAE", "city": "Dubai",
                "location": "Marina", "items": [{"name": "Burger", "quantity": 1}],
            })
        self.assertEqual(disabled.status_code, 503)
        self.assertEqual(compare.status_code, 200)

        rejected = self.client.post(
            "/checkout-feedback",
            json=feedback,
            headers={"X-Admin-Token": "wrong-token"},
        )
        self.assertEqual(rejected.status_code, 403)
        accepted = self.client.post("/checkout-feedback", json=feedback)
        self.assertEqual(accepted.status_code, 200, accepted.text)

    def test_locations_are_actual_configured_distinct_records(self):
        self.assertEqual(self.client.get("/meta/locations").json(), [])
        self.assertEqual(self.client.get("/meta/restaurants", params={
            "location": "Dubai Silicon Oasis",
        }).status_code, 404)
        empty_summary = self.client.get("/meta/summary").json()
        self.assertEqual(empty_summary["location_count"], 0)
        self.assertEqual(empty_summary["platforms"], [])
        self.assertEqual(empty_summary["restaurant_count"], 0)
        self.assertIsNone(empty_summary["latest_successful_collection_at"])
        self.assertEqual(empty_summary["freshness_distribution"], {
            "fresh": 0, "recent": 0, "aging": 0, "stale": 0, "unknown": 0,
        })
        old_time = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        self._save_menu(collected_at=old_time, menu_items=[{"name": "Burger", "price_aed": 12, "available": True}])
        self._save_menu(collected_at=old_time, menu_items=[{"name": "Burger", "price_aed": 13, "available": True}])
        self._save_menu(platform="Noon Food", collected_at=old_time, menu_items=[
            {"name": "Burger", "price_aed": 14, "available": True},
        ])
        self._save_menu(restaurant="Jazeel", collected_at=old_time, menu_items=[
            {"name": "Fattoush", "price_aed": 15, "available": True},
        ])
        self._save_menu(location="", menu_items=[{"name": "Ignored", "price_aed": 1, "available": True}])

        locations = self.client.get("/meta/locations").json()
        self.assertEqual(locations, [{
            "country": "UAE", "city": "Dubai", "location": "Dubai Silicon Oasis",
        }])
        restaurants = self.client.get("/meta/restaurants", params={
            "location": "Dubai Silicon Oasis",
        }).json()
        self.assertEqual({row["restaurant_id"] for row in restaurants}, {"McDonald's", "Jazeel"})
        self.assertEqual(
            {row["platform"] for row in restaurants if row["restaurant_id"] == "McDonald's"},
            {"Talabat", "Noon Food"},
        )
        self.assertTrue(all(row["location"] == locations[0]["location"] for row in restaurants))
        restaurant_id = next(row["restaurant_id"] for row in restaurants if row["platform"] == "Talabat")
        menu_response = self.client.get("/menu", params={
            "restaurant": restaurant_id, "location": locations[0]["location"],
            "platform": "Talabat",
        })
        self.assertEqual(menu_response.status_code, 200)
        summary = self.client.get("/meta/summary").json()
        self.assertEqual(summary["location_count"], 1)
        self.assertEqual(summary["platform_count"], 2)
        self.assertEqual(summary["restaurant_count"], 2)
        self.assertEqual(summary["freshness_distribution"]["stale"], 3)

    def test_restaurant_rows_include_validated_configured_handoff_urls(self):
        self._save_menu(platform="Talabat", menu_items=[{
            "name": "Burger", "price_aed": 10, "available": True,
        }])
        self._save_menu(platform="Noon Food", menu_items=[{
            "name": "Burger", "price_aed": 10, "available": True,
        }])
        response = self.client.get("/meta/restaurants", params={
            "location": "Dubai Silicon Oasis", "country": "UAE", "city": "Dubai",
        })
        self.assertEqual(response.status_code, 200)
        rows = response.json()
        expected_fields = {
            "restaurant", "restaurant_id", "platform", "location", "country", "city",
            "handoff_url",
        }
        self.assertTrue(all(set(row) == expected_fields for row in rows))
        configured_urls = {
            (config.platform, config.restaurant): config.url
            for config in CONFIGURATION_CATALOG
            if config.location == "Dubai Silicon Oasis" and config.restaurant == "McDonald's"
        }
        handoff_by_platform = {
            row["platform"]: row["handoff_url"]
            for row in rows if row["restaurant_id"] == "McDonald's"
        }
        self.assertEqual(handoff_by_platform, {
            platform: configured_urls[(platform, "McDonald's")]
            for platform in ("Talabat", "Noon Food")
        })

    def test_restaurant_rows_hide_invalid_configured_handoff_urls(self):
        invalid_urls = (
            "http://www.talabat.com/menu",
            "https://example.com/menu",
            None,
            "not a URL",
        )
        for index, url in enumerate(invalid_urls):
            restaurant = f"Metro Cafe {index}"
            configuration = CollectionConfiguration(
                platform="Talabat", country="UAE", city="Dubai", restaurant=restaurant,
                location="Central", url=url, items=("Burger",),
            )
            with self.subTest(url=url), patch(
                "configurations.CONFIGURATION_CATALOG",
                CONFIGURATION_CATALOG + (configuration,),
            ):
                self._save_menu(
                    restaurant=restaurant, location="Central",
                    menu_items=[{"name": "Burger", "price_aed": 10, "available": True}],
                )
                response = self.client.get("/meta/restaurants", params={
                    "location": "Central", "country": "UAE", "city": "Dubai",
                })
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()[0]["handoff_url"], None)

    def test_restaurant_resolution_errors_and_city_country_filters(self):
        self.assertEqual(self.client.get("/meta/restaurants").status_code, 422)
        self.assertEqual(self.client.get("/meta/restaurants", params={"location": "Unknown"}).status_code, 404)
        config_dubai = CollectionConfiguration(
            platform="Talabat", country="UAE", city="Dubai", restaurant="Metro Cafe",
            location="Central", url="https://example.test/dubai", items=("Burger",),
        )
        config_abudhabi = CollectionConfiguration(
            platform="Talabat", country="UAE", city="Abu Dhabi", restaurant="Metro Cafe",
            location="Central", url="https://example.test/abudhabi", items=("Burger",),
        )
        with patch("configurations.CONFIGURATION_CATALOG", CONFIGURATION_CATALOG + (config_dubai, config_abudhabi)):
            self._save_menu(restaurant="Metro Cafe", location="Central", menu_items=[
                {"name": "Burger", "price_aed": 10, "available": True},
            ])
            self._save_menu(restaurant="Metro Cafe", location="Central", city="Abu Dhabi", menu_items=[
                {"name": "Burger", "price_aed": 11, "available": True},
            ])
            ambiguous = self.client.get("/meta/restaurants", params={"location": "Central"})
            self.assertEqual(ambiguous.status_code, 400)
            configured_locations = self.client.get("/meta/locations").json()
            self.assertEqual(
                {(row["country"], row["city"], row["location"]) for row in configured_locations},
                {("UAE", "Dubai", "Central"), ("UAE", "Abu Dhabi", "Central")},
            )
            resolved = self.client.get("/meta/restaurants", params={
                "location": "Central", "country": "UAE", "city": "Dubai",
            })
            self.assertEqual(resolved.status_code, 200)
            self.assertEqual({row["city"] for row in resolved.json()}, {"Dubai"})
            self.assertEqual(self.client.get("/menu", params={
                "restaurant": "Metro Cafe", "location": "Central",
            }).status_code, 400)

    def test_menu_search_nulls_platforms_and_limits(self):
        old_time = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        menu_items = [
            {"name": f"Burger {index:03}", "price_aed": 10 + index, "available": True}
            for index in range(105)
        ]
        menu_items.append({"name": "Mystery Item", "price_aed": None, "available": None})
        menu_items.append({"name": "Äpfel Getränk", "price_aed": 5, "available": True})
        self._save_menu(collected_at=old_time, menu_items=menu_items)
        self._save_menu(platform="Noon Food", menu_items=[
            {"name": "Burger Noon", "price_aed": 20, "available": True},
        ])
        self._save_menu(location="Deira", menu_items=[
            {"name": "Deira Only", "price_aed": 99, "available": True},
        ])
        response = self.client.get("/menu", params={
            "restaurant": "McDonald's", "location": "Dubai Silicon Oasis",
        })
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["limit_scope"], "per_platform")
        self.assertEqual({row["platform"] for row in result["platforms"]}, {"Talabat", "Noon Food"})
        talabat = next(row for row in result["platforms"] if row["platform"] == "Talabat")
        self.assertEqual(len(talabat["items"]), 50)
        self.assertTrue(talabat["items_truncated"])
        self.assertEqual(talabat["freshness_status"], "stale")

        searched = self.client.get("/menu", params={
            "restaurant": "McDonald's", "location": "Dubai Silicon Oasis", "q": "mYsTeRy",
        })
        mystery = next(row for row in searched.json()["platforms"] if row["platform"] == "Talabat")["items"]
        self.assertEqual(len(mystery), 1)
        self.assertIsNone(mystery[0]["price"])
        self.assertEqual(mystery[0]["price_status"], "unknown")
        self.assertIsNone(mystery[0]["available"])
        unicode_search = self.client.get("/menu", params={
            "restaurant": "McDonald's", "location": "Dubai Silicon Oasis", "q": "äPFEL",
        })
        unicode_items = next(
            row for row in unicode_search.json()["platforms"] if row["platform"] == "Talabat"
        )["items"]
        self.assertEqual([row["name"] for row in unicode_items], ["Äpfel Getränk"])
        self.assertEqual(self.client.get("/menu", params={
            "restaurant": "McDonald's", "location": "Dubai Silicon Oasis", "q": "Deira Only",
        }).json()["platforms"][0]["items"], [])

        self.assertEqual(self.client.get("/menu", params={
            "restaurant": "McDonald's", "location": "Dubai Silicon Oasis", "limit": 0,
        }).status_code, 422)
        self.assertEqual(self.client.get("/menu", params={
            "restaurant": "McDonald's", "location": "Dubai Silicon Oasis", "limit": 101,
        }).status_code, 422)
        maximum = self.client.get("/menu", params={
            "restaurant": "McDonald's", "location": "Dubai Silicon Oasis", "limit": 100,
        })
        self.assertEqual(maximum.status_code, 200)
        max_talabat = next(row for row in maximum.json()["platforms"] if row["platform"] == "Talabat")
        self.assertEqual(len(max_talabat["items"]), 100)
        self.assertTrue(max_talabat["items_truncated"])
        self.assertEqual(self.client.get("/menu", params={
            "restaurant": "McDonald's", "location": "Dubai Silicon Oasis", "platform": "Fake Platform",
        }).status_code, 404)
        self.assertEqual(self.client.get("/menu", params={"location": "Dubai Silicon Oasis"}).status_code, 422)

    def test_menu_never_falls_back_after_closed_failed_or_empty_state(self):
        base_time = datetime.now(timezone.utc) - timedelta(hours=3)
        self._save_menu(collected_at=base_time.isoformat(), menu_items=[
            {"name": "Burger", "price_aed": 10, "available": True},
        ])
        closed_at = base_time + timedelta(minutes=1)
        self._save_menu(
            collected_at=closed_at.isoformat(), menu_items=[], menu_status="closed", store_open=False,
        )
        params = {
            "restaurant": "McDonald's", "location": "Dubai Silicon Oasis", "platform": "Talabat",
        }
        closed = self.client.get("/menu", params=params).json()["platforms"][0]
        self.assertEqual(closed["status"], "closed")
        self.assertEqual(closed["checked_at"], closed_at.isoformat())
        self.assertEqual(closed["items"], [])

        failed_at = closed_at + timedelta(minutes=1)
        database.record_collection_run(
            platform="Talabat", country="UAE", city="Dubai", restaurant="McDonald's",
            location="Dubai Silicon Oasis", started_at=failed_at.isoformat(),
            completed_at=failed_at.isoformat(), duration_seconds=1, status="failed",
            snapshot_id=None, items_collected=0, error_message="timeout",
        )
        failed = self.client.get("/menu", params=params).json()["platforms"][0]
        self.assertEqual(failed["status"], "collection_failed")
        self.assertEqual(failed["checked_at"], failed_at.isoformat())
        self.assertEqual(failed["items"], [])

        empty_at = failed_at + timedelta(minutes=1)
        self._save_menu(
            collected_at=empty_at.isoformat(), menu_items=[], menu_status="empty", store_open=True,
        )
        empty = self.client.get("/menu", params=params).json()["platforms"][0]
        self.assertEqual(empty["status"], "empty")
        self.assertEqual(empty["checked_at"], empty_at.isoformat())
        self.assertEqual(empty["items"], [])

    def test_menu_preserves_items_when_price_and_availability_are_unknown(self):
        self._save_menu(menu_items=[{
            "name": "Unknown Item", "price_aed": None, "available": None,
        }])

        response = self.client.get("/menu", params={
            "restaurant": "McDonald's", "location": "Dubai Silicon Oasis", "platform": "Talabat",
        })

        self.assertEqual(response.status_code, 200)
        platform = response.json()["platforms"][0]
        self.assertEqual(platform["status"], "available")
        self.assertTrue(platform["available"])
        self.assertEqual(platform["items"][0]["name"], "Unknown Item")
        self.assertIsNone(platform["items"][0]["price"])
        self.assertIsNone(platform["items"][0]["available"])

    def test_stale_menu_keeps_valid_and_unknown_items_but_excludes_invalid_rows(self):
        old_time = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        self._save_menu(collected_at=old_time, menu_items=[
            {"name": "Stale Valid", "price_aed": 12, "available": True},
            {"name": "Unknown Price", "price_aed": None, "available": None},
            {"name": "Malformed Price", "price_aed": "not a price", "available": True},
            {"name": "Zero Price", "price_aed": 0, "available": True},
            {"name": "", "price_aed": 5, "available": True},
        ])

        response = self.client.get("/menu", params={
            "restaurant": "McDonald's", "location": "Dubai Silicon Oasis",
            "platform": "Talabat",
        })

        self.assertEqual(response.status_code, 200)
        platform = response.json()["platforms"][0]
        self.assertEqual(platform["status"], "collection_partial")
        self.assertFalse(platform["available"])
        self.assertEqual(platform["freshness_status"], "stale")
        self.assertTrue(platform["should_refresh"])
        self.assertEqual(platform["invalid_item_count"], 3)
        self.assertEqual([row["name"] for row in platform["items"]], [
            "Stale Valid", "Unknown Price",
        ])
        self.assertEqual(platform["items"][0]["price"], 12.0)
        self.assertEqual(platform["items"][0]["price_status"], "valid")
        self.assertIsNone(platform["items"][1]["price"])
        self.assertEqual(platform["items"][1]["price_status"], "unknown")

    def test_menu_validation_and_summary_success_timestamp(self):
        self.assertEqual(self.client.get("/menu", params={
            "restaurant": "McDonald's", "location": "Unknown",
        }).status_code, 404)
        self.assertEqual(self.client.get("/menu", params={
            "restaurant": "Not Configured", "location": "Dubai Silicon Oasis",
        }).status_code, 404)

        snapshot_time = datetime.now(timezone.utc).isoformat()
        self._save_menu(collected_at=snapshot_time, menu_items=[
            {"name": "Burger", "price_aed": 10, "available": True},
        ])
        menu_state = self.client.get("/menu", params={
            "restaurant": "McDonald's", "location": "Dubai Silicon Oasis",
        }).json()
        no_data_platform = next(
            row for row in menu_state["platforms"] if row["platform"] == "Noon Food"
        )
        self.assertEqual(no_data_platform["status"], "no_data")
        self.assertIsNone(no_data_platform["checked_at"])
        self.assertEqual(no_data_platform["items"], [])
        success_time = (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat()
        database.record_collection_run(
            platform="Talabat", country="UAE", city="Dubai", restaurant="McDonald's",
            location="Dubai Silicon Oasis", started_at=success_time, completed_at=success_time,
            duration_seconds=1, status="success", snapshot_id=1, items_collected=1,
        )
        failure_time = datetime.now(timezone.utc).isoformat()
        database.record_collection_run(
            platform="Talabat", country="UAE", city="Dubai", restaurant="McDonald's",
            location="Dubai Silicon Oasis", started_at=failure_time, completed_at=failure_time,
            duration_seconds=1, status="failed", snapshot_id=None, items_collected=0,
            error_message="timeout",
        )
        no_snapshot_success_time = datetime.now(timezone.utc).isoformat()
        database.record_collection_run(
            platform="Talabat", country="UAE", city="Dubai", restaurant="McDonald's",
            location="Dubai Silicon Oasis", started_at=no_snapshot_success_time,
            completed_at=no_snapshot_success_time, duration_seconds=1, status="success",
            snapshot_id=None, items_collected=0,
        )
        no_data = self.client.get("/menu", params={
            "restaurant": "McDonald's", "location": "Dubai Silicon Oasis", "platform": "Talabat",
        }).json()["platforms"][0]
        self.assertEqual(no_data["status"], "no_data")
        self.assertEqual(no_data["checked_at"], no_snapshot_success_time)
        summary = self.client.get("/meta/summary").json()
        self.assertEqual(summary["latest_successful_collection_at"], success_time)
        self.assertEqual(summary["location_count"], 1)
        self.assertEqual(summary["platform_count"], 1)
        self.assertEqual(summary["restaurant_count"], 1)
        self.assertEqual(summary["freshness_distribution"]["unknown"], 1)
        mismatched_success_time = (datetime.now(timezone.utc) + timedelta(minutes=1)).isoformat()
        database.record_collection_run(
            platform="Talabat", country="UAE", city="Dubai", restaurant="McDonald's",
            location="Deira", started_at=mismatched_success_time,
            completed_at=mismatched_success_time, duration_seconds=1, status="success",
            snapshot_id=1, items_collected=1,
        )
        summary_after_mismatch = self.client.get("/meta/summary").json()
        self.assertEqual(summary_after_mismatch["latest_successful_collection_at"], success_time)


if __name__ == "__main__":
    unittest.main()