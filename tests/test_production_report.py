import hashlib
import io
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import database
import main


class ProductionReportTests(unittest.TestCase):
    def setUp(self):
        self.original_database_path = database.DB_NAME
        self.temp_dir = tempfile.TemporaryDirectory()
        database.DB_NAME = os.path.join(self.temp_dir.name, "source.sqlite")
        database.create_database()

    def tearDown(self):
        database.DB_NAME = self.original_database_path
        self.temp_dir.cleanup()

    def test_cli_generates_report_from_unchanged_database_snapshot(self):
        collected_at = datetime.now(timezone.utc).isoformat()
        item_names = ("Burger", "Fries", "Soda")
        for platform, price in (("Talabat", 10), ("Noon Food", 12)):
            items = [
                {"name": name, "price_aed": price, "platform_item_id": f"{platform}-{index}"}
                for index, name in enumerate(item_names)
            ]
            database.save_data({
                "platform": platform, "country": "UAE", "city": "Dubai",
                "restaurant": "Report Cafe", "location": "Marina", "rating": None,
                "delivery_fee_aed": 4, "service_fee_aed": 1, "discount_aed": None,
                "eta_minutes": None, "collected_at": collected_at,
                "items": items, "menu_items": items,
            })
        conn = sqlite3.connect(database.DB_NAME)
        try:
            snapshot_id = conn.execute(
                "SELECT id FROM restaurant_snapshots WHERE platform = 'Talabat'"
            ).fetchone()[0]
            conn.execute(
                """
                INSERT INTO menu_items (
                    snapshot_id, item_name, price_aed, category, available, platform_item_id
                ) VALUES (?, 'Burger', 10, 'Meals', 1, 'Talabat-0')
                """,
                (snapshot_id,),
            )
            conn.commit()
        finally:
            conn.close()
        for item_name in item_names:
            canonical = database.ensure_canonical_item(
                restaurant="Report Cafe", canonical_name=item_name
            )
            for platform in ("Talabat", "Noon Food"):
                database.record_item_mapping(
                    canonical_item_id=canonical["id"], platform=platform,
                    platform_item_name=item_name, match_method="exact_normalized",
                    status="confirmed",
                )

        source_path = database.DB_NAME
        report_path = os.path.join(self.temp_dir.name, "report.md")
        before_hash = hashlib.sha256(Path(source_path).read_bytes()).hexdigest()
        output = io.StringIO()
        with patch("sys.argv", [
            "main.py", "--production-report", "--production-database", source_path,
            "--production-report-output", report_path,
        ]), patch("sys.stdout", output):
            self.assertEqual(main.main(), 0)

        result = json.loads(output.getvalue())
        with open(report_path, "r", encoding="utf-8") as report_file:
            report_text = report_file.read()
        after_hash = hashlib.sha256(Path(source_path).read_bytes()).hexdigest()

        self.assertTrue(result["production_database_unchanged"])
        self.assertEqual(before_hash, after_hash)
        self.assertEqual(result["summary"]["valid_price_gap_comparisons"], 1)
        self.assertEqual(result["summary"]["comparable_item_observations"], 3)
        self.assertEqual(result["summary"]["menu_rows"], 7)
        self.assertEqual(result["summary"]["distinct_items"], 6)
        self.assertIn("Report Cafe", report_text)
        self.assertIn("Talabat", report_text)
        self.assertIn("Noon Food", report_text)
        self.assertIn("2.00", report_text)
        self.assertIn("Production database writes: `none`", report_text)
        self.assertIn("menu rows: **7**; distinct items: **6**", report_text)
        self.assertIn("Reason/classification", report_text)
        self.assertIn("Source value", report_text)


if __name__ == "__main__":
    unittest.main()
