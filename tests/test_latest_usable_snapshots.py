import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

import database
from scheduler import ScheduleSettings, collection_health


class LatestUsableSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.original_database_path = database.DB_NAME
        self.temp_dir = tempfile.TemporaryDirectory()
        database.DB_NAME = os.path.join(self.temp_dir.name, "latest-usable.sqlite")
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

    def _save(
        self, *, restaurant, collected_at, menu_status="available", price=10,
        has_menu_row=True,
    ):
        return database.save_data({
            "platform": "Talabat",
            "country": "UAE",
            "city": "Dubai",
            "restaurant": restaurant,
            "location": "Dubai Silicon Oasis",
            "rating": None,
            "delivery_fee_aed": None,
            "service_fee_aed": None,
            "discount_aed": None,
            "eta_minutes": None,
            "collected_at": collected_at.isoformat(),
            "store_open": True,
            "menu_status": menu_status,
            "items": [{"name": "Burger", "price_aed": price}] if has_menu_row else [],
            "menu_items": ([{
                "name": "Burger",
                "price_aed": price,
                "available": True,
                "platform_item_id": "burger-1",
            }] if has_menu_row else []),
        })

    def _record_run(self, *, restaurant, status, snapshot_id, at):
        return database.record_collection_run(
            platform="Talabat",
            country="UAE",
            city="Dubai",
            restaurant=restaurant,
            location="Dubai Silicon Oasis",
            started_at=at.isoformat(),
            completed_at=at.isoformat(),
            duration_seconds=1,
            status=status,
            snapshot_id=snapshot_id,
            items_collected=1 if snapshot_id is not None else 0,
            error_message=None if status != "failed" else "all items invalid",
        )

    def _health_platform(self):
        health = collection_health(now=self.now, settings=self.settings)
        return next(row for row in health["platforms"] if row["platform"] == "Talabat")

    def test_failed_snapshot_is_ignored_and_legacy_snapshot_still_counts(self):
        legacy_time = self.now - timedelta(hours=3)
        legacy_id = self._save(
            restaurant="Legacy Cafe",
            collected_at=legacy_time,
        )
        failed_time = self.now - timedelta(minutes=5)
        failed_id = self._save(
            restaurant="Legacy Cafe",
            collected_at=failed_time,
        )
        self._record_run(
            restaurant="Legacy Cafe",
            status="failed",
            snapshot_id=failed_id,
            at=failed_time,
        )

        conn = database.connect_database()
        try:
            latest = database.get_latest_usable_snapshots(conn)
        finally:
            conn.close()
        self.assertIn(legacy_id, {row["id"] for row in latest})
        self.assertNotIn(failed_id, {row["id"] for row in latest})

        platform = self._health_platform()
        self.assertEqual(platform["last_successful_snapshot_at"], legacy_time.isoformat())
        self.assertTrue(platform["stale"])

        report = database.get_collection_health_report(
            platform="Talabat", restaurant="Legacy Cafe",
        )
        target = next(
            row for row in report["per_target"]
            if row["restaurant"] == "Legacy Cafe"
            and row["platform"] == "Talabat"
        )
        self.assertEqual(target["latest_snapshot_id"], legacy_id)
        self.assertEqual(target["latest_run_status"], "failed")

    def test_partial_run_snapshot_counts_as_latest(self):
        partial_time = self.now - timedelta(minutes=5)
        partial_id = self._save(
            restaurant="Partial Cafe",
            collected_at=partial_time,
            menu_status="collection_partial",
        )
        self._record_run(
            restaurant="Partial Cafe",
            status="partial",
            snapshot_id=partial_id,
            at=partial_time,
        )

        conn = database.connect_database()
        try:
            latest = database.get_latest_usable_snapshots(conn)
        finally:
            conn.close()
        self.assertIn(partial_id, {row["id"] for row in latest})

        platform = self._health_platform()
        self.assertEqual(platform["last_successful_snapshot_at"], partial_time.isoformat())
        self.assertFalse(platform["stale"])

    def test_snapshot_without_menu_rows_is_not_usable(self):
        baseline_time = self.now - timedelta(hours=2)
        baseline_id = self._save(
            restaurant="Empty Latest Cafe",
            collected_at=baseline_time,
        )
        empty_time = self.now - timedelta(minutes=5)
        empty_id = self._save(
            restaurant="Empty Latest Cafe",
            collected_at=empty_time,
            menu_status="empty",
            has_menu_row=False,
        )

        conn = database.connect_database()
        try:
            latest = database.get_latest_usable_snapshots(conn)
        finally:
            conn.close()
        latest_by_identity = {
            row["restaurant"]: row["id"]
            for row in latest
        }
        self.assertEqual(latest_by_identity["Empty Latest Cafe"], baseline_id)
        self.assertNotEqual(latest_by_identity["Empty Latest Cafe"], empty_id)

    def test_all_invalid_failed_run_without_snapshot_does_not_refresh_health(self):
        baseline_time = self.now - timedelta(hours=3)
        self._save(restaurant="Invalid Cafe", collected_at=baseline_time)
        failed_time = self.now - timedelta(minutes=1)
        self._record_run(
            restaurant="Invalid Cafe",
            status="failed",
            snapshot_id=None,
            at=failed_time,
        )

        platform = self._health_platform()
        self.assertEqual(platform["last_successful_snapshot_at"], baseline_time.isoformat())
        self.assertTrue(platform["stale"])

    def test_analytics_and_price_history_ignore_failed_latest_price(self):
        baseline_time = self.now - timedelta(days=1)
        self._save(
            restaurant="Price Cafe",
            collected_at=baseline_time,
            price=10,
        )
        failed_time = self.now - timedelta(minutes=5)
        failed_id = self._save(
            restaurant="Price Cafe",
            collected_at=failed_time,
            price=20,
        )
        self._record_run(
            restaurant="Price Cafe",
            status="error",
            snapshot_id=failed_id,
            at=failed_time,
        )

        analytics = database.get_analytics(limit=20)
        burger_change = next(
            row for row in analytics["price_changes"]
            if row["item"] == "Burger" and row["platform"] == "Talabat"
        )
        self.assertEqual(burger_change["latest_price"], 10)

        history = database.get_menu_price_history(
            restaurant="Price Cafe",
            platform="Talabat",
            country="UAE",
            city="Dubai",
            location="Dubai Silicon Oasis",
            item="Burger",
        )
        self.assertIsNotNone(history)
        self.assertIsNone(history["current_price"])
        self.assertEqual(history["current_availability"], "collection_failed")
        self.assertEqual(history["latest_historical_price"], 10)
        self.assertEqual(history["observation_count"], 1)


if __name__ == "__main__":
    unittest.main()
