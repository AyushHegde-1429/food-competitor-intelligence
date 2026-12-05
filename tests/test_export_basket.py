import csv
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import database
from scripts.export_basket import CSV_COLUMNS


class BasketExporterTests(unittest.TestCase):
    def test_cli_exports_cartly_fields_from_explicit_temporary_database(self):
        original_database_path = database.DB_NAME
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "validation.sqlite"
            output_path = Path(temp_dir) / "validation.csv"
            database.DB_NAME = str(database_path)
            try:
                database.create_database()
                for platform, price in (("Talabat", 10), ("Noon Food", 12)):
                    collected_at = "2026-10-06T12:00:00+00:00"
                    snapshot_id = database.save_data(
                        {
                            "platform": platform,
                            "country": "UAE",
                            "city": "Dubai",
                            "restaurant": "Exporter Cafe",
                            "location": "Marina",
                            "rating": None,
                            "delivery_fee_aed": None,
                            "service_fee_aed": None,
                            "discount_aed": None,
                            "eta_minutes": None,
                            "collected_at": collected_at,
                            "items": [],
                            "menu_items": [
                                {
                                    "name": "Burger",
                                    "price_aed": price,
                                    "available": True,
                                }
                            ],
                        }
                    )
                    database.record_collection_run(
                        platform=platform,
                        country="UAE",
                        city="Dubai",
                        restaurant="Exporter Cafe",
                        location="Marina",
                        started_at=collected_at,
                        completed_at=collected_at,
                        duration_seconds=1,
                        status="success",
                        snapshot_id=snapshot_id,
                        items_collected=1,
                    )
            finally:
                database.DB_NAME = original_database_path

            project_root = Path(__file__).resolve().parents[1]
            subprocess.run(
                [
                    sys.executable,
                    str(project_root / "scripts" / "export_basket.py"),
                    "--restaurant",
                    "Exporter Cafe",
                    "--country",
                    "UAE",
                    "--city",
                    "Dubai",
                    "--location",
                    "Marina",
                    "--item",
                    "Burger",
                    "1",
                    "--db",
                    str(database_path),
                    "--output",
                    str(output_path),
                ],
                check=True,
                cwd=project_root,
                env=os.environ.copy(),
                capture_output=True,
                text=True,
            )

            with output_path.open(newline="", encoding="utf-8") as file:
                reader = csv.DictReader(file)
                self.assertEqual(tuple(reader.fieldnames or ()), CSV_COLUMNS)
                rows = list(reader)
            self.assertEqual(len(rows), 2)
            self.assertEqual({row["platform"] for row in rows}, {"Talabat", "Noon Food"})
            self.assertEqual(
                {row["cartly_unit_price"] for row in rows}, {"10.0", "12.0"}
            )
            self.assertEqual(
                {row["cartly_service_fee_estimate"] for row in rows},
                {"0.9", "1.9"},
            )
            for row in rows:
                self.assertEqual(row["location"], "UAE / Dubai / Marina")
                self.assertEqual(row["cartly_subtotal"], row["cartly_unit_price"])
                self.assertEqual(row["app_subtotal"], "")
                self.assertEqual(row["cash_handling_fee_shown"], "")

    def test_incomplete_platform_has_blank_basket_values_and_additive_note(self):
        import database

        original_database_path = database.DB_NAME
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "validation.sqlite"
            output_path = Path(temp_dir) / "validation.csv"
            database.DB_NAME = str(database_path)
            try:
                database.create_database()
                for platform, items in (
                    ("Talabat", [("Burger", 10)]),
                    ("Noon Food", [("Burger", 12), ("Fries", 5)]),
                ):
                    collected_at = "2026-10-06T12:00:00+00:00"
                    snapshot_id = database.save_data(
                        {
                            "platform": platform,
                            "country": "UAE",
                            "city": "Dubai",
                            "restaurant": "Exporter Cafe",
                            "location": "Marina",
                            "rating": None,
                            "delivery_fee_aed": None,
                            "service_fee_aed": None,
                            "discount_aed": None,
                            "eta_minutes": None,
                            "collected_at": collected_at,
                            "items": [],
                            "menu_items": [
                                {
                                    "name": name,
                                    "price_aed": price,
                                    "available": True,
                                }
                                for name, price in items
                            ],
                        }
                    )
                    database.record_collection_run(
                        platform=platform,
                        country="UAE",
                        city="Dubai",
                        restaurant="Exporter Cafe",
                        location="Marina",
                        started_at=collected_at,
                        completed_at=collected_at,
                        duration_seconds=1,
                        status="success",
                        snapshot_id=snapshot_id,
                        items_collected=len(items),
                    )
            finally:
                database.DB_NAME = original_database_path

            project_root = Path(__file__).resolve().parents[1]
            subprocess.run(
                [
                    sys.executable,
                    str(project_root / "scripts" / "export_basket.py"),
                    "--restaurant",
                    "Exporter Cafe",
                    "--country",
                    "UAE",
                    "--city",
                    "Dubai",
                    "--location",
                    "Marina",
                    "--item",
                    "Burger",
                    "1",
                    "--item",
                    "Fries",
                    "1",
                    "--db",
                    str(database_path),
                    "--output",
                    str(output_path),
                ],
                check=True,
                cwd=project_root,
                env=os.environ.copy(),
                capture_output=True,
                text=True,
            )

            with output_path.open(newline="", encoding="utf-8") as file:
                rows = list(csv.DictReader(file))
            talabat_rows = [row for row in rows if row["platform"] == "Talabat"]
            noon_rows = [row for row in rows if row["platform"] == "Noon Food"]
            self.assertEqual(len(talabat_rows), 2)
            self.assertEqual(len(noon_rows), 2)
            for row in talabat_rows:
                self.assertEqual(row["cartly_subtotal"], "")
                self.assertEqual(row["cartly_service_fee_estimate"], "")
                self.assertIn(
                    "incomplete on this platform in Cartly", row["notes"]
                )
            missing = next(row for row in talabat_rows if row["item"] == "Fries")
            self.assertIn("Not found in Cartly menu", missing["notes"])
            self.assertIn(
                "incomplete on this platform in Cartly", missing["notes"]
            )
            self.assertEqual({row["cartly_subtotal"] for row in noon_rows}, {"17.0"})
            self.assertEqual(
                {row["cartly_service_fee_estimate"] for row in noon_rows}, {"1.9"}
            )


if __name__ == "__main__":
    unittest.main()
