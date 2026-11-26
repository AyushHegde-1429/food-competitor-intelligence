import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import api
import database
from configurations import CollectionConfiguration
from scheduler import (
    CollectionScheduler,
    HostCircuitBreaker,
    ScheduleSettings,
    collection_health,
)


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.original_database_path = database.DB_NAME
        self.temp_dir = tempfile.TemporaryDirectory()
        database.DB_NAME = os.path.join(self.temp_dir.name, "scheduler.sqlite")
        database.create_database()
        self.now = datetime(2026, 11, 26, 12, tzinfo=timezone.utc)
        self.settings = ScheduleSettings(
            interval_minutes=60,
            host_min_delay_seconds=0,
            host_jitter_seconds=0,
            blocked_cooldown_hours=1,
            platforms=frozenset({"talabat", "noon food"}),
        )

    def tearDown(self):
        database.DB_NAME = self.original_database_path
        self.temp_dir.cleanup()

    def _configuration(self, platform, restaurant, host):
        return CollectionConfiguration(
            platform=platform,
            country="UAE",
            city="Dubai",
            restaurant=restaurant,
            location="Dubai Silicon Oasis",
            url=f"https://{host}/restaurant",
            items=("Burger",),
        )

    def test_interval_minimum_and_environment_defaults(self):
        defaults = ScheduleSettings.from_env({})
        self.assertEqual(defaults.interval_minutes, 180)
        self.assertEqual(defaults.platforms, frozenset({"noon food"}))
        with self.assertRaisesRegex(ValueError, "at least 60"):
            ScheduleSettings.from_env({"SCHEDULE_INTERVAL_MINUTES": "59"})

    def test_talabat_targets_are_skipped_unless_platform_is_configured(self):
        configurations = [
            self._configuration("Talabat", "Talabat Cafe", "talabat.com"),
            self._configuration("Noon Food", "Noon Cafe", "food.noon.com"),
        ]
        called_platforms = []

        def fake_runner(*, configuration, **_kwargs):
            called_platforms.append(configuration.platform)
            return {"status": "success"}

        default_scheduler = CollectionScheduler(
            settings=ScheduleSettings.from_env({}),
            configurations=configurations,
            run_target=fake_runner,
            now=lambda: self.now,
        )
        default_scheduler.run_once()
        self.assertEqual(called_platforms, ["Noon Food"])

        called_platforms.clear()
        opt_in_scheduler = CollectionScheduler(
            settings=ScheduleSettings.from_env({"SCHEDULE_PLATFORMS": "Noon Food, Talabat"}),
            configurations=configurations,
            run_target=fake_runner,
            now=lambda: self.now,
        )
        opt_in_scheduler.run_once()
        self.assertEqual(called_platforms, ["Talabat", "Noon Food"])

    def test_circuit_breaker_opens_on_second_block_and_closes_after_cooldown(self):
        breaker = HostCircuitBreaker(cooldown=timedelta(hours=1))
        first = self.now
        self.assertFalse(breaker.record_response("talabat.com", 403, first))
        self.assertTrue(breaker.record_response("talabat.com", 429, first))
        self.assertTrue(breaker.is_blocked("talabat.com", first + timedelta(minutes=59)))
        self.assertFalse(breaker.is_blocked("talabat.com", first + timedelta(hours=1)))
        self.assertEqual(breaker.blocked_hosts(first + timedelta(hours=1)), [])

    def test_scheduler_records_blocked_targets_and_continues_other_hosts(self):
        configurations = [
            self._configuration("Talabat", "Blocked 1", "talabat.com"),
            self._configuration("Talabat", "Blocked 2", "talabat.com"),
            self._configuration("Talabat", "Skipped 3", "talabat.com"),
            self._configuration("Noon Food", "Other Host", "food.noon.com"),
        ]
        def fake_runner(*, configuration, failure_status, **_kwargs):
            if configuration.platform == "Talabat":
                request = httpx.Request("GET", configuration.url)
                response = httpx.Response(403, request=request)
                failure = httpx.HTTPStatusError(
                    "403 Forbidden", request=request, response=response
                )
                status = failure_status(failure)
                database.record_collection_run(
                    platform=configuration.platform,
                    country=configuration.country,
                    city=configuration.city,
                    restaurant=configuration.restaurant,
                    location=configuration.location,
                    started_at=self.now.isoformat(),
                    completed_at=self.now.isoformat(),
                    duration_seconds=0,
                    status=status,
                    snapshot_id=None,
                    error_message=str(failure),
                )
                return {"status": status}
            return {"status": "success"}

        scheduler = CollectionScheduler(
            settings=self.settings,
            configurations=configurations,
            run_target=fake_runner,
            now=lambda: self.now,
            monotonic=lambda: 0,
            jitter=lambda _low, _high: 0,
            sleep=lambda _delay: None,
        )
        with patch("database.execute_collection_run", side_effect=fake_runner):
            summary = scheduler.run_once()

        self.assertEqual(summary["targets_ok"], 1)
        self.assertEqual(summary["targets_failed"], 3)
        self.assertEqual(summary["blocked_hosts"], ["talabat.com"])
        runs = database.get_collection_runs(limit=10)
        self.assertEqual(
            {run["restaurant"]: run["status"] for run in runs},
            {"Blocked 1": "failed", "Blocked 2": "blocked", "Skipped 3": "blocked"},
        )

    def test_failed_target_preserves_last_successful_snapshot(self):
        configuration = self._configuration("Talabat", "Snapshot Cafe", "talabat.com")
        existing_snapshot = database.save_data(
            {
                "platform": "Talabat",
                "country": "UAE",
                "city": "Dubai",
                "restaurant": "Snapshot Cafe",
                "location": "Dubai Silicon Oasis",
                "rating": None,
                "delivery_fee_aed": None,
                "service_fee_aed": None,
                "discount_aed": None,
                "eta_minutes": None,
                "collected_at": self.now.isoformat(),
                "items": [{"name": "Burger", "price_aed": 12}],
                "menu_items": [{"name": "Burger", "price_aed": 12, "available": True}],
            }
        )
        request = httpx.Request("GET", configuration.url)
        response = httpx.Response(403, request=request)

        class BlockedCollector:
            def collect(self, **_kwargs):
                raise httpx.HTTPStatusError(
                    "403 Forbidden", request=request, response=response
                )

        scheduler = CollectionScheduler(
            settings=self.settings,
            configurations=[configuration],
            now=lambda: self.now,
            monotonic=lambda: 0,
            sleep=lambda _delay: None,
            jitter=lambda _low, _high: 0,
        )
        with patch("collectors.get_collector", return_value=BlockedCollector()):
            result = scheduler.run_once()

        snapshots = database.list_snapshots(restaurant="Snapshot Cafe")
        self.assertEqual(result["targets_failed"], 1)
        self.assertEqual(len(snapshots), 1)
        self.assertEqual(snapshots[0]["id"], existing_snapshot)
        self.assertEqual(database.get_collection_runs(limit=1)[0]["status"], "failed")

    def test_heartbeat_and_collection_health_endpoint_shape(self):
        database.save_data(
            {
                "platform": "Talabat",
                "country": "UAE",
                "city": "Dubai",
                "restaurant": "Health Cafe",
                "location": "Dubai Silicon Oasis",
                "rating": None,
                "delivery_fee_aed": None,
                "service_fee_aed": None,
                "discount_aed": None,
                "eta_minutes": None,
                "collected_at": self.now.isoformat(),
                "items": [],
                "menu_items": [{"name": "Burger", "price_aed": 10, "available": True}],
            }
        )
        with patch("scheduler._now_utc", return_value=self.now):
            scheduler = CollectionScheduler(
                settings=self.settings,
                configurations=[],
                now=lambda: self.now,
            )
            heartbeat = scheduler.run_once()
            payload = collection_health(now=self.now, settings=self.settings)

        self.assertEqual(heartbeat["targets_ok"], 0)
        self.assertEqual(payload["last_run_at"], self.now.isoformat())
        self.assertEqual(payload["targets_failed"], 0)
        self.assertEqual(payload["blocked_hosts"], [])
        self.assertEqual(payload["interval_minutes"], 60)
        talabat = next(row for row in payload["platforms"] if row["platform"] == "Talabat")
        self.assertEqual(talabat["age_seconds"], 0)
        self.assertFalse(talabat["stale"])
        with TestClient(api.app) as client:
            response = client.get("/health/collection")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            set(response.json()),
            {
                "last_run_at",
                "targets_ok",
                "targets_failed",
                "blocked_hosts",
                "interval_minutes",
                "platforms",
            },
        )

    def test_database_connections_use_wal_and_busy_timeout(self):
        conn = database.connect_database()
        try:
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            self.assertEqual(
                conn.execute("PRAGMA busy_timeout").fetchone()[0],
                database.SQLITE_BUSY_TIMEOUT_MS,
            )
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
