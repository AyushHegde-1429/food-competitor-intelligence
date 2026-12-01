import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import database
import api
import main
from collectors.base import CollectorParseError
from collectors.noon import NoonCollector
from collectors.pricing import parse_menu_price, parse_source_number
from collectors.talabat import TalabatCollector
from configurations import CONFIGURATION_CATALOG, is_executable
from fastapi.testclient import TestClient


class DataQualityHardeningTests(unittest.TestCase):
    def setUp(self):
        self.original_database_path = database.DB_NAME
        self.original_admin_token = os.environ.get("CARTLY_ADMIN_TOKEN")
        self.temp_dir = tempfile.TemporaryDirectory()
        database.DB_NAME = os.path.join(self.temp_dir.name, "quality.sqlite")
        database.create_database()
        os.environ["CARTLY_ADMIN_TOKEN"] = "test-admin-token"

    def tearDown(self):
        database.DB_NAME = self.original_database_path
        if self.original_admin_token is None:
            os.environ.pop("CARTLY_ADMIN_TOKEN", None)
        else:
            os.environ["CARTLY_ADMIN_TOKEN"] = self.original_admin_token
        self.temp_dir.cleanup()

    def _configuration(self, *, executable, excluded=()):
        excluded_keys = {
            (item.platform.casefold(), item.restaurant.casefold(), (item.location or "").casefold())
            for item in excluded
        }
        return next(
            item for item in CONFIGURATION_CATALOG
            if is_executable(item) is executable
            and (item.platform.casefold(), item.restaurant.casefold(), (item.location or "").casefold()) not in excluded_keys
        )

    def _snapshot(self, configuration, *, collected_at, menu_items, store_open=True, menu_status=None, items=None):
        return database.save_data({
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
            "collected_at": collected_at,
            "store_open": store_open,
            "menu_status": menu_status,
            "items": items or [],
            "menu_items": menu_items,
        })

    def test_duplicate_names_are_classified_after_source_id_deduplication(self):
        config = self._configuration(executable=True)
        names = [
            {"name": "Exact Burger", "price_aed": 10, "category": "Meals", "platform_item_id": "same"},
            {"name": "Exact Burger", "price_aed": 10, "category": "Meals", "platform_item_id": "same"},
            {"name": "Repeated Wrap", "price_aed": 12, "category": "Meals", "platform_item_id": "source-a"},
            {"name": "Repeated Wrap", "price_aed": 13, "category": "Meals", "platform_item_id": "source-b"},
            {"name": "A&B Bowl", "price_aed": 8, "category": "Sides", "platform_item_id": "amp"},
            {"name": "A and B Bowl", "price_aed": 8, "category": "Sides", "platform_item_id": "and"},
            {"name": "Extra Cheese", "price_aed": 2, "category": "Add-ons", "platform_item_id": "extra-a"},
            {"name": "Extra-Cheese", "price_aed": 2, "category": "Add-ons", "platform_item_id": "extra-b"},
        ]
        snapshot_id = self._snapshot(
            config, collected_at=datetime.now(timezone.utc).isoformat(),
            menu_items=names, store_open=True, menu_status="available",
        )

        report = database.get_data_quality_report()
        duplicate_groups = [
            issue for issue in report["issues"]
            if issue["issue_type"] == "duplicate_normalized_item" and issue["snapshot_id"] == snapshot_id
        ]
        classifications = {issue["classification"] for issue in duplicate_groups}

        self.assertEqual(classifications, {
            "same_source_item_multiple_records",
            "normalization_collision", "legitimate_variant_or_modifier",
        })
        collision = next(issue for issue in duplicate_groups if issue["classification"] == "normalization_collision")
        self.assertEqual(collision["original_names"], ["A and B Bowl", "A&B Bowl"])
        self.assertEqual(collision["duplicate_count"], 1)
        self.assertEqual(len(collision["source_records"]), 2)
        self.assertEqual(report["duplicate_extra_record_count"], 3)

    def test_invalid_prices_are_retained_as_raw_values_but_excluded_from_analytics(self):
        config = self._configuration(executable=True)
        self.assertEqual(parse_source_number("AED 1,234.50"), 1234.5)
        self.assertIsNone(parse_source_number("price approx 12 AED"))
        self.assertEqual(parse_menu_price("price approx 12 AED"), "price approx 12 AED")
        from collectors.noon import _find_item_price as find_noon_item_price
        from collectors.talabat import _find_item_price as find_talabat_item_price
        malformed_source_item = [{"name": "Malformed", "price": "price approx 12 AED"}]
        self.assertEqual(find_noon_item_price(malformed_source_item, "Malformed"), "price approx 12 AED")
        self.assertEqual(find_talabat_item_price(malformed_source_item, "Malformed"), "price approx 12 AED")

        snapshot_id = self._snapshot(
            config, collected_at=datetime.now(timezone.utc).isoformat(), store_open=True,
            menu_status="available",
            items=[
                {"name": "Listed Zero", "price_aed": 0},
                {"name": "Listed Negative", "price_aed": -2},
                {"name": "Valid Listed Item", "price_aed": 15},
            ],
            menu_items=[
                {"name": "Malformed Price", "price_aed": "price approx 12 AED", "available": True},
                {"name": "Zero Price", "price_aed": 0, "available": True},
                {"name": "Negative Price", "price_aed": -2, "available": True},
                {"name": "Infinite Price", "price_aed": float("inf"), "available": True},
                {"name": "Valid Price", "price_aed": 15, "available": True},
            ],
        )
        conn = sqlite3.connect(database.DB_NAME)
        try:
            stored = conn.execute(
                "SELECT COUNT(*) FROM menu_items WHERE snapshot_id = ? AND item_name IN (?, ?, ?, ?)",
                (snapshot_id, "Malformed Price", "Zero Price", "Negative Price", "Infinite Price"),
            ).fetchone()[0]
            self.assertEqual(stored, 0)
            rejected = conn.execute(
                "SELECT reason, raw_price FROM rejected_menu_items WHERE snapshot_id = ?",
                (snapshot_id,),
            ).fetchall()
            self.assertEqual(len(rejected), 4)
            self.assertTrue(all(row[0] == "invalid_price" for row in rejected))
            self.assertIn(("invalid_price", "price approx 12 AED"), rejected)
        finally:
            conn.close()

        quality = database.get_snapshot_collection_quality(snapshot_id)
        self.assertEqual(quality["completeness_status"], "partial")
        self.assertEqual(quality["rejected_item_count"], 4)
        self.assertEqual(database.get_price_history(
            restaurant=config.restaurant, country=config.country, city=config.city,
            location=config.location, item="Listed Zero", platform=config.platform, days=3650,
        ), [])
        self.assertEqual(database.get_price_history(
            restaurant=config.restaurant, country=config.country, city=config.city,
            location=config.location, item="Listed Negative", platform=config.platform, days=3650,
        ), [])
        analytics = database.get_analytics()
        self.assertEqual(analytics["number_of_price_observations"], 1)

    def test_collection_validation_preserves_unknown_price_and_availability(self):
        database.validate_collection_data({
            "items": [{"name": "Requested Item", "price_aed": None}],
            "menu_items": [{"name": "Unknown Item", "price_aed": None, "available": None}],
        })

    def test_legacy_closed_empty_and_parser_failure_are_distinguished(self):
        config = self._configuration(executable=True)
        now = datetime.now(timezone.utc)
        closed_id = self._snapshot(
            config, collected_at=now.isoformat(), menu_items=[], items=[],
            store_open=False, menu_status="closed",
        )
        database.record_collection_run(
            platform=config.platform, country=config.country, city=config.city,
            restaurant=config.restaurant, location=config.location,
            started_at=now.isoformat(), completed_at=now.isoformat(), duration_seconds=1,
            status="success", snapshot_id=closed_id, items_collected=0, error_message=None,
        )

        empty_config = self._configuration(executable=True, excluded=(config,))
        empty_id = self._snapshot(
            empty_config, collected_at=now.isoformat(), menu_items=[], items=[],
            store_open=True, menu_status="empty",
        )
        database.record_collection_run(
            platform=empty_config.platform, country=empty_config.country, city=empty_config.city,
            restaurant=empty_config.restaurant, location=empty_config.location,
            started_at=now.isoformat(), completed_at=now.isoformat(), duration_seconds=1,
            status="success", snapshot_id=empty_id, items_collected=0, error_message=None,
        )

        legacy_config = self._configuration(executable=True, excluded=(config, empty_config))
        database.conn_execute(
            "INSERT INTO restaurant_snapshots(platform,country,city,restaurant,location,collected_at) VALUES(?,?,?,?,?,?)",
            (legacy_config.platform, legacy_config.country, legacy_config.city, legacy_config.restaurant,
             legacy_config.location, now.isoformat()),
        )
        legacy_snapshot_id = 3
        database.conn_execute(
            "INSERT INTO item_prices(snapshot_id,item_name,price_aed) VALUES(?,?,?)",
            (legacy_snapshot_id, "Legacy Listed Item", 5),
        )
        failed_config = self._configuration(executable=True, excluded=(config, empty_config, legacy_config))
        database.record_collection_run(
            platform=failed_config.platform, country=failed_config.country, city=failed_config.city,
            restaurant=failed_config.restaurant, location=failed_config.location,
            started_at=now.isoformat(), completed_at=now.isoformat(), duration_seconds=0.1,
            status="failed", snapshot_id=None, items_collected=0,
            error_message=str(CollectorParseError("menu.items was missing")),
        )

        report = database.get_data_quality_report()
        empty_findings = [issue for issue in report["issues"] if issue["issue_type"] == "empty_menu"]
        self.assertTrue(any(issue["snapshot_id"] == closed_id and issue["reason"] == "restaurant_closed_or_unavailable" for issue in empty_findings))
        self.assertTrue(any(issue["snapshot_id"] == empty_id and issue["reason"] == "source_returned_empty_menu" for issue in empty_findings))
        self.assertTrue(any(issue["snapshot_id"] == legacy_snapshot_id and issue["issue_type"] == "legacy_item_prices_only" for issue in report["issues"]))
        self.assertTrue(any(issue["issue_type"] == "parser_failure" for issue in report["issues"]))
        self.assertFalse(any(issue["snapshot_id"] == legacy_snapshot_id and issue["issue_type"] == "empty_menu" for issue in report["issues"]))

    def test_collection_wrapper_records_parser_failures_separately(self):
        class BrokenMenuCollector:
            def collect(self, **kwargs):
                raise CollectorParseError("menu.items was missing")

        configuration = SimpleNamespace(
            platform="Test Platform", country="UAE", city="Dubai", restaurant="Parser Cafe",
            location="Marina", url="https://example.test", items=(),
        )
        with patch("collectors.get_collector", return_value=BrokenMenuCollector()):
            result = database.execute_collection_run(configuration=configuration)

        self.assertEqual(result["status"], "failed")
        self.assertIn("parser_error:", result["error"])
        report = database.get_data_quality_report()
        parser_issues = [issue for issue in report["issues"] if issue["issue_type"] == "parser_failure"]
        self.assertEqual(len(parser_issues), 1)
        self.assertEqual(parser_issues[0]["reason"], "parser_failure")

    def test_collectors_distinguish_closed_menu_from_missing_parser_payload(self):
        talabat_args = {
            "platform": "Talabat", "country": "UAE", "city": "Dubai",
            "restaurant": "Parser Cafe", "location": "Marina",
            "url": "https://example.test/restaurant", "items": [],
        }
        closed_page = {"props": {"pageProps": {
            "initialMenuState": {"restaurant": {"name": "Parser Cafe", "isOpen": False}, "menuData": None}
        }}}
        response = SimpleNamespace(text="html", raise_for_status=lambda: None)
        with patch("collectors.talabat.httpx.get", return_value=response), \
                patch("collectors.talabat._extract_next_data", return_value=closed_page):
            closed = TalabatCollector().collect(**talabat_args)
        self.assertEqual(closed.menu_status, "closed")
        self.assertFalse(closed.store_open)
        self.assertEqual(closed.menu_items, [])

        open_page = {"props": {"pageProps": {
            "initialMenuState": {"restaurant": {"name": "Parser Cafe", "isOpen": True}, "menuData": None}
        }}}
        with patch("collectors.talabat.httpx.get", return_value=response), \
                patch("collectors.talabat._extract_next_data", return_value=open_page):
            with self.assertRaises(CollectorParseError):
                TalabatCollector().collect(**talabat_args)

        noon_args = {
            "platform": "Noon Food", "country": "UAE", "city": "Dubai",
            "restaurant": "Parser Cafe", "location": "Dubai Silicon Oasis",
            "url": "https://food.noon.com/outlet/TEST/", "items": [],
        }
        with patch("collectors.noon._get_catalog", return_value={}), \
                patch("collectors.noon._get_guest_data", return_value={
                    "name": "Parser Cafe", "isOpen": False, "menu": None,
                }):
            closed = NoonCollector().collect(**noon_args)
        self.assertEqual(closed.menu_status, "closed")
        self.assertFalse(closed.store_open)

        with patch("collectors.noon._get_catalog", return_value={}), \
                patch("collectors.noon._get_guest_data", return_value={
                    "name": "Parser Cafe", "isOpen": True, "menu": {},
                }):
            with self.assertRaises(CollectorParseError):
                NoonCollector().collect(**noon_args)

    def test_noon_parser_errors_are_not_swallowed_by_request_retries(self):
        response = SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: [],
        )
        with patch("collectors.noon.httpx.post", return_value=response) as request:
            with self.assertRaises(CollectorParseError):
                from collectors.noon import _get_guest_data

                _get_guest_data("TEST", 25, 55)
        request.assert_called_once()

    def test_all_invalid_collection_prices_are_recorded_and_collection_fails(self):
        configuration = SimpleNamespace(
            platform="Talabat", country="UAE", city="Dubai", restaurant="Invalid Price Cafe",
            location="Marina", url="https://example.test", items=(),
        )
        payload = {
            "platform": configuration.platform, "country": configuration.country,
            "city": configuration.city, "restaurant": configuration.restaurant,
            "location": configuration.location, "collected_at": datetime.now(timezone.utc).isoformat(),
            "items": [], "menu_items": [{"name": "Bad Burger", "price_aed": -2, "available": True}],
            "delivery_fee_aed": None, "service_fee_aed": None, "discount_aed": None,
            "rating": None, "eta_minutes": None,
        }
        collection_result = SimpleNamespace(
            to_dict=lambda: payload, menu_status="available", menu_items=payload["menu_items"],
        )
        collector = SimpleNamespace(collect=lambda **kwargs: collection_result)
        with patch("collectors.get_collector", return_value=collector):
            result = database.execute_collection_run(configuration=configuration)

        self.assertEqual(result["status"], "failed")
        self.assertIn("no valid menu items", result["error"])
        snapshots = database.list_snapshots(restaurant=configuration.restaurant)
        self.assertEqual(len(snapshots), 1)
        snapshot_id = snapshots[0]["id"]
        conn = sqlite3.connect(database.DB_NAME)
        try:
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM rejected_menu_items WHERE snapshot_id = ?",
                (snapshot_id,),
            ).fetchone()[0], 1)
        finally:
            conn.close()
        self.assertEqual(database.get_collection_runs(limit=1)[0]["status"], "failed")

        database.save_data({
            "platform": configuration.platform, "country": configuration.country,
            "city": configuration.city, "restaurant": configuration.restaurant,
            "location": configuration.location, "rating": None,
            "delivery_fee_aed": None, "service_fee_aed": None, "discount_aed": None,
            "eta_minutes": None, "collected_at": datetime.now(timezone.utc).isoformat(),
            "items": [{"name": "Burger", "price_aed": 10}],
            "menu_items": [{"name": "Burger", "price_aed": 10, "available": True}],
        })
        with patch("api.get_collector", return_value=collector), TestClient(
            api.app, headers={"X-Admin-Token": "test-admin-token"}
        ) as client:
            response = client.post("/collections", json={
                "platform": configuration.platform, "country": configuration.country,
                "city": configuration.city, "restaurant": configuration.restaurant,
                "location": configuration.location, "url": configuration.url, "items": [],
            })
        self.assertEqual(response.status_code, 502)
        self.assertEqual(len(database.list_snapshots(restaurant=configuration.restaurant)), 3)
        self.assertEqual(database.get_collection_runs(limit=1)[0]["status"], "failed")
        comparison = database.compare_basket(
            restaurant=configuration.restaurant, country=configuration.country,
            city=configuration.city, location=configuration.location,
            items=[{"name": "Burger", "quantity": 1}],
        )
        talabat = next(row for row in comparison["platforms"] if row["platform"] == "Talabat")
        self.assertFalse(talabat["available"])
        self.assertEqual(talabat["current_availability"], "collection_failed")

    def test_cli_records_all_invalid_prices_and_reports_failure(self):
        configuration = SimpleNamespace(
            platform="Talabat", country="UAE", city="Dubai", restaurant="CLI Price Cafe",
            location="Marina", url="https://example.test", items=(),
        )
        payload = {
            "platform": configuration.platform, "country": configuration.country,
            "city": configuration.city, "restaurant": configuration.restaurant,
            "location": configuration.location, "collected_at": datetime.now(timezone.utc).isoformat(),
            "rating": None, "delivery_fee_aed": None, "service_fee_aed": None,
            "discount_aed": None, "eta_minutes": None, "items": [],
            "menu_items": [{"name": "Bad Burger", "price_aed": 0, "available": True}],
        }
        collector = SimpleNamespace(
            collect=lambda **kwargs: SimpleNamespace(to_dict=lambda: payload),
        )
        database.save_data({
            "platform": configuration.platform, "country": configuration.country,
            "city": configuration.city, "restaurant": configuration.restaurant,
            "location": configuration.location, "rating": None,
            "delivery_fee_aed": None, "service_fee_aed": None, "discount_aed": None,
            "eta_minutes": None, "collected_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
            "items": [{"name": "Burger", "price_aed": 10}],
            "menu_items": [{"name": "Burger", "price_aed": 10, "available": True}],
        })
        with patch("sys.argv", ["main.py"]), \
                patch.object(main, "_selected_configuration", return_value=configuration), \
                patch.object(main, "create_database"), \
                patch.object(main, "get_collector", return_value=collector), \
                patch.object(main.config, "OUTPUT_DIR", self.temp_dir.name):
            self.assertEqual(main.main(), 1)
        self.assertEqual(len(database.list_snapshots(restaurant=configuration.restaurant)), 2)
        self.assertEqual(database.get_collection_runs(limit=1)[0]["status"], "failed")
        comparison = database.compare_basket(
            restaurant=configuration.restaurant, country=configuration.country,
            city=configuration.city, location=configuration.location,
            items=[{"name": "Burger", "quantity": 1}],
        )
        talabat = next(row for row in comparison["platforms"] if row["platform"] == "Talabat")
        self.assertFalse(talabat["available"])
        self.assertEqual(talabat["current_availability"], "collection_failed")

    def test_collection_snapshot_uses_configured_identity_and_location(self):
        configuration = SimpleNamespace(
            platform="Test Platform", country="UAE", city="Dubai", restaurant="Configured Cafe",
            location="Marina", url="https://example.test", items=(),
        )
        payload = {
            "platform": "Wrong Platform", "country": "Other Country", "city": "Other City",
            "restaurant": "Different Source Restaurant", "location": "New Marina",
            "collected_at": datetime.now(timezone.utc).isoformat(), "items": [],
            "menu_items": [{"name": "Burger", "price_aed": 10, "available": True}],
            "delivery_fee_aed": None, "service_fee_aed": None, "discount_aed": None,
            "rating": None, "eta_minutes": None,
        }
        collection_result = SimpleNamespace(
            to_dict=lambda: payload, menu_status="available", menu_items=payload["menu_items"],
        )
        collector = SimpleNamespace(collect=lambda **kwargs: collection_result)
        with patch("collectors.get_collector", return_value=collector):
            result = database.execute_collection_run(configuration=configuration)

        self.assertEqual(result["status"], "success", result)
        snapshot = database.get_snapshot(result["snapshot_id"])
        self.assertEqual(snapshot["platform"], configuration.platform)
        self.assertEqual(snapshot["country"], configuration.country)
        self.assertEqual(snapshot["city"], configuration.city)
        self.assertEqual(snapshot["restaurant"], configuration.restaurant)
        self.assertEqual(snapshot["location"], configuration.location)

    def test_collection_with_unnamed_menu_item_is_not_reported_successful(self):
        configuration = SimpleNamespace(
            platform="Talabat", country="UAE", city="Dubai", restaurant="Unnamed Item Cafe",
            location="Marina", url="https://example.test", items=(),
        )
        payload = {
            "platform": configuration.platform, "country": configuration.country,
            "city": configuration.city, "restaurant": configuration.restaurant,
            "location": configuration.location, "collected_at": datetime.now(timezone.utc).isoformat(),
            "items": [], "menu_items": [{"name": "  ", "price_aed": 10, "available": True}],
            "delivery_fee_aed": None, "service_fee_aed": None, "discount_aed": None,
            "rating": None, "eta_minutes": None,
        }
        result_value = SimpleNamespace(
            to_dict=lambda: payload, menu_status="available", menu_items=payload["menu_items"],
        )
        collector = SimpleNamespace(collect=lambda **kwargs: result_value)
        with patch("collectors.get_collector", return_value=collector):
            result = database.execute_collection_run(configuration=configuration)

        self.assertEqual(result["status"], "failed")
        self.assertIn("without a name", result["error"])
        self.assertEqual(database.list_snapshots(restaurant=configuration.restaurant), [])

    def test_html_error_page_is_rejected_as_a_collector_parse_failure(self):
        response = SimpleNamespace(text="<html><title>Access denied</title></html>", raise_for_status=lambda: None)
        with patch("collectors.talabat.httpx.get", return_value=response):
            with self.assertRaises(CollectorParseError):
                TalabatCollector().collect(
                    platform="Talabat", country="UAE", city="Dubai", restaurant="Parser Cafe",
                    location="Marina", url="https://example.test/restaurant", items=[],
                )

    def test_large_price_jump_is_flagged_in_data_quality_report(self):
        config = self._configuration(executable=True)
        first_time = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        second_time = datetime.now(timezone.utc).isoformat()
        self._snapshot(
            config, collected_at=first_time, menu_items=[{"name": "Jump Burger", "price_aed": 10}],
        )
        second_snapshot_id = self._snapshot(
            config, collected_at=second_time, menu_items=[{"name": "Jump Burger", "price_aed": 40}],
        )

        report = database.get_data_quality_report()
        jumps = [issue for issue in report["issues"] if issue["issue_type"] == "suspicious_price_jump"]

        self.assertTrue(any(
            issue["snapshot_id"] == second_snapshot_id and issue["change_multiple"] == 4.0
            for issue in jumps
        ))
        self.assertIn("suspicious_price_jumps", report["checks_run"])

    def test_existing_data_quality_api_exposes_classification_additively(self):
        config = self._configuration(executable=True)
        self._snapshot(
            config, collected_at=datetime.now(timezone.utc).isoformat(),
            menu_items=[
                {"name": "Burger & Fries", "price_aed": 10},
                {"name": "Burger and Fries", "price_aed": 10},
            ],
        )
        with TestClient(api.app, headers={"X-Admin-Token": "test-admin-token"}) as client:
            response = client.get("/data-quality")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("issue_count", payload)
        self.assertIn("issues", payload)
        self.assertEqual(payload["duplicate_classification_counts"]["normalization_collision"], 1)
        self.assertEqual(payload["duplicate_extra_record_count"], 1)

    def test_target_status_distinguishes_never_repeated_stale_closed_fresh_and_unexecutable(self):
        now = datetime.now(timezone.utc)
        configs = []
        for candidate in CONFIGURATION_CATALOG:
            if is_executable(candidate) and all(candidate != existing for existing in configs):
                configs.append(candidate)
            if len(configs) == 5:
                break
        self.assertEqual(len(configs), 5)
        fresh_config, stale_config, closed_config, failed_config, never_config = configs
        unavailable_config = self._configuration(executable=False, excluded=configs)

        fresh_id = self._snapshot(
            fresh_config, collected_at=now.isoformat(), menu_items=[{"name": "Fresh Item", "price_aed": 10}],
            items=[{"name": "Fresh Item", "price_aed": 10}], store_open=True, menu_status="available",
        )
        database.record_collection_run(
            platform=fresh_config.platform, country=fresh_config.country, city=fresh_config.city,
            restaurant=fresh_config.restaurant, location=fresh_config.location,
            started_at=now.isoformat(), completed_at=now.isoformat(), duration_seconds=1,
            status="success", snapshot_id=fresh_id, items_collected=1, error_message=None,
        )
        stale_time = (now - timedelta(days=2)).isoformat()
        self._snapshot(
            stale_config, collected_at=stale_time, menu_items=[{"name": "Old Item", "price_aed": 10}],
            items=[{"name": "Old Item", "price_aed": 10}], store_open=True, menu_status="available",
        )
        closed_time = now.isoformat()
        closed_id = self._snapshot(
            closed_config, collected_at=closed_time, menu_items=[], items=[],
            store_open=False, menu_status="closed",
        )
        database.record_collection_run(
            platform=closed_config.platform, country=closed_config.country, city=closed_config.city,
            restaurant=closed_config.restaurant, location=closed_config.location,
            started_at=closed_time, completed_at=closed_time, duration_seconds=1,
            status="success", snapshot_id=closed_id, items_collected=0, error_message=None,
        )
        for attempt in range(3):
            attempt_time = (now - timedelta(minutes=3 - attempt)).isoformat()
            database.record_collection_run(
                platform=failed_config.platform, country=failed_config.country, city=failed_config.city,
                restaurant=failed_config.restaurant, location=failed_config.location,
                started_at=attempt_time, completed_at=attempt_time, duration_seconds=1,
                status="failed", snapshot_id=None, items_collected=0, error_message="network timeout",
            )

        health = database.get_collection_health_report()
        def target_for(configuration):
            return next(row for row in health["per_target"]
                        if row["restaurant"] == configuration.restaurant
                        and row["platform"] == configuration.platform
                        and row["location"] == configuration.location)

        self.assertEqual(target_for(fresh_config)["target_status"], "current_data")
        self.assertEqual(target_for(fresh_config)["freshness_status"], "fresh")
        self.assertEqual(target_for(stale_config)["target_status"], "successful_but_stale")
        self.assertEqual(target_for(closed_config)["target_status"], "closed_or_unavailable_menu")
        self.assertEqual(target_for(failed_config)["target_status"], "repeated_collection_failures")
        self.assertEqual(target_for(never_config)["target_status"], "never_collected")
        self.assertEqual(target_for(unavailable_config)["target_status"], "not_executable")

    def test_collection_health_uses_run_snapshot_link_when_source_name_is_an_alias(self):
        configuration = next(
            item for item in CONFIGURATION_CATALOG
            if item.restaurant == "Wagamama" and item.platform == "Talabat" and is_executable(item)
        )
        now = datetime.now(timezone.utc)
        snapshot_id = self._snapshot(
            configuration, collected_at=(now - timedelta(days=10)).isoformat(),
            menu_items=[{"name": "Wagamama Bowl", "price_aed": 20}],
            items=[{"name": "Wagamama Bowl", "price_aed": 20}],
            store_open=True, menu_status="available",
        )
        database.conn_execute(
            "UPDATE restaurant_snapshots SET restaurant = ? WHERE id = ?",
            ("Wagamama Restaurant", snapshot_id),
        )
        run_time = now.isoformat()
        database.record_collection_run(
            platform=configuration.platform, country=configuration.country, city=configuration.city,
            restaurant=configuration.restaurant, location=configuration.location,
            started_at=run_time, completed_at=run_time, duration_seconds=1,
            status="success", snapshot_id=snapshot_id, items_collected=1, error_message=None,
        )

        report = database.get_collection_health_report(restaurant=configuration.restaurant)
        target = next(row for row in report["per_target"]
                      if row["restaurant"] == configuration.restaurant
                      and row["platform"] == configuration.platform
                      and row["location"] == configuration.location)

        self.assertEqual(target["latest_snapshot_id"], snapshot_id)
        self.assertEqual(target["latest_run_status"], "success")
        self.assertEqual(target["target_status"], "successful_but_stale")
        self.assertEqual(target["freshness_status"], "stale")
        self.assertTrue(any(issue["issue_type"] == "stale_restaurant"
                            and issue.get("snapshot_id") == snapshot_id
                            for issue in report["issues"]))


if __name__ == "__main__":
    unittest.main()
