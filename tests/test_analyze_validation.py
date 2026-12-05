import csv
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.export_basket import CSV_COLUMNS


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class ValidationAnalyzerTests(unittest.TestCase):
    def test_cli_summarizes_synthetic_rows_and_writes_the_report(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "filled.csv"
            output = Path(temp_dir) / "summary.md"
            rows = [
                self._row(
                    "incomplete",
                    "Alpha Cafe",
                    "Talabat",
                    "Burger",
                    cartly_unit_price="10",
                    app_unit_price="12",
                    cartly_subtotal="15",
                    app_subtotal="12",
                    app_pre_discount_subtotal="120",
                    cartly_service_fee_estimate="4.50",
                    app_service_fee="4.50",
                    app_delivery_fee="4",
                    cash_handling_fee_shown="",
                    notes="",
                ),
                self._row(
                    "incomplete",
                    "Alpha Cafe",
                    "Talabat",
                    "Fries",
                    cartly_unit_price="5",
                    app_unit_price="",
                    cartly_subtotal="15",
                    app_subtotal="12",
                    app_pre_discount_subtotal="120",
                    cartly_service_fee_estimate="4.50",
                    app_service_fee="4.50",
                    app_delivery_fee="4",
                    notes="Not found in app",
                ),
                self._row(
                    "incomplete",
                    "Alpha Cafe",
                    "Noon Food",
                    "Burger",
                    cartly_unit_price="10",
                    app_unit_price="11",
                    cartly_subtotal="15",
                    app_subtotal="17",
                    app_pre_discount_subtotal="10",
                    cartly_service_fee_estimate="1.90",
                    app_service_fee="1.90",
                    app_delivery_fee="5",
                    payment_method="cash",
                    cash_handling_fee_shown="2",
                ),
                self._row(
                    "incomplete",
                    "Alpha Cafe",
                    "Noon Food",
                    "Fries",
                    cartly_unit_price="5",
                    app_unit_price="6",
                    cartly_subtotal="15",
                    app_subtotal="17",
                    app_pre_discount_subtotal="10",
                    cartly_service_fee_estimate="1.90",
                    app_service_fee="1.90",
                    app_delivery_fee="5",
                    payment_method="cash",
                    cash_handling_fee_shown="2",
                ),
                self._row(
                    "tie",
                    "Beta Cafe",
                    "Talabat",
                    "Wrap",
                    cartly_unit_price="20",
                    app_unit_price="20",
                    cartly_subtotal="20",
                    app_subtotal="20",
                    app_pre_discount_subtotal="20",
                    cartly_service_fee_estimate="1.00",
                    app_service_fee="1.00",
                    app_delivery_fee="6",
                    app_tax="",
                    app_discount="",
                    app_total="",
                ),
                self._row(
                    "tie",
                    "Beta Cafe",
                    "Noon Food",
                    "Wrap",
                    cartly_unit_price="20",
                    app_unit_price="20",
                    cartly_subtotal="20",
                    app_subtotal="20",
                    app_pre_discount_subtotal="20",
                    cartly_service_fee_estimate="1.90",
                    app_service_fee="1.90",
                    app_delivery_fee="5",
                    app_tax="",
                    app_discount="",
                    app_total="",
                ),
            ]
            with source.open("w", newline="", encoding="utf-8") as file:
                fieldnames: list[str] = list(CSV_COLUMNS)
                writer = csv.DictWriter(file, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(rows)

            completed = subprocess.run(
                [
                    sys.executable,
                    str(PROJECT_ROOT / "scripts" / "analyze_validation.py"),
                    str(source),
                    "--output",
                    str(output),
                ],
                check=True,
                cwd=PROJECT_ROOT,
                env=os.environ.copy(),
                capture_output=True,
                text=True,
            )

            report = output.read_text(encoding="utf-8")
            self.assertEqual(completed.stdout.strip(), report.strip())
            self.assertIn("within AED 1 (inclusive)", report)
            self.assertIn("explicitly not found=1", report)
            self.assertIn("Maximum-capped rule cases", report)
            self.assertIn("Minimum-clamped rule cases", report)
            self.assertIn("Ties (both Cartly and app subtotals tie): 1/1", report)
            self.assertIn("excluded rows (blank app price without an explicit not-found note)=0", report)
            self.assertIn("restaurants=2", report)
            self.assertIn("## Caveats", report)
            self.assertIn("2 baskets across 2 restaurants", report)

    def test_incomplete_cartly_platforms_are_excluded_from_basket_metrics(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "filled.csv"
            output = Path(temp_dir) / "summary.md"
            rows = [
                self._row(
                    "complete",
                    "Alpha Cafe",
                    "Talabat",
                    "Burger",
                    cartly_unit_price="10",
                    app_unit_price="10",
                    cartly_subtotal="10",
                    app_subtotal="10",
                    app_pre_discount_subtotal="10",
                    cartly_service_fee_estimate="0.9",
                    app_service_fee="0.9",
                    app_delivery_fee="4",
                ),
                self._row(
                    "complete",
                    "Alpha Cafe",
                    "Noon Food",
                    "Burger",
                    cartly_unit_price="11",
                    app_unit_price="11",
                    cartly_subtotal="11",
                    app_subtotal="11",
                    app_pre_discount_subtotal="11",
                    cartly_service_fee_estimate="1.9",
                    app_service_fee="1.9",
                    app_delivery_fee="4",
                ),
                self._row(
                    "app-has-item",
                    "Alpha Cafe",
                    "Talabat",
                    "Fries",
                    app_unit_price="5",
                    cartly_subtotal="",
                    app_subtotal="5",
                    app_pre_discount_subtotal="5",
                    cartly_service_fee_estimate="",
                    app_service_fee="0.9",
                    app_delivery_fee="4",
                    notes="Not found in Cartly menu; incomplete on this platform in Cartly",
                ),
                self._row(
                    "app-has-item",
                    "Alpha Cafe",
                    "Noon Food",
                    "Fries",
                    cartly_unit_price="6",
                    app_unit_price="6",
                    cartly_subtotal="6",
                    app_subtotal="6",
                    app_pre_discount_subtotal="6",
                    cartly_service_fee_estimate="1.9",
                    app_service_fee="1.9",
                    app_delivery_fee="4",
                ),
                self._row(
                    "app-also-missing",
                    "Alpha Cafe",
                    "Talabat",
                    "Wrap",
                    cartly_subtotal="",
                    app_subtotal="",
                    app_pre_discount_subtotal="",
                    cartly_service_fee_estimate="",
                    app_service_fee="",
                    app_delivery_fee="4",
                    notes="Not found in app; incomplete on this platform in Cartly",
                ),
                self._row(
                    "app-also-missing",
                    "Alpha Cafe",
                    "Noon Food",
                    "Wrap",
                    cartly_unit_price="8",
                    app_unit_price="8",
                    cartly_subtotal="8",
                    app_subtotal="8",
                    app_pre_discount_subtotal="8",
                    cartly_service_fee_estimate="1.9",
                    app_service_fee="1.9",
                    app_delivery_fee="4",
                ),
            ]
            with source.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=list(CSV_COLUMNS))
                writer.writeheader()
                writer.writerows(rows)

            completed = subprocess.run(
                [
                    sys.executable,
                    str(PROJECT_ROOT / "scripts" / "analyze_validation.py"),
                    str(source),
                    "--output",
                    str(output),
                ],
                check=True,
                cwd=PROJECT_ROOT,
                env=os.environ.copy(),
                capture_output=True,
                text=True,
            )
            report = output.read_text(encoding="utf-8")
            self.assertEqual(completed.stdout.strip(), report.strip())
            self.assertIn("**Match rate:** 2/3", report)
            self.assertIn(
                "**Basket subtotal:** exact match 1/1", report
            )
            self.assertIn(
                "incomplete on this platform in Cartly=2, "
                "other blank/conflicting values=0",
                report,
            )
            self.assertIn(
                "**Service fee rule accuracy** (recomputed from app pre-discount subtotal): "
                "exact 1/1",
                report,
            )
            self.assertIn(
                "**Cartly service-fee estimate error:** exact 1/1", report
            )
            self.assertIn(
                "Complete on both Talabat and Noon Food: n=1; excluded "
                "incomplete baskets=2",
                report,
            )
            self.assertIn(
                "explicitly incomplete on a Cartly platform=2 (2 rows)", report
            )

    @staticmethod
    def _row(
        basket_id,
        restaurant,
        platform,
        item,
        *,
        cartly_unit_price="",
        app_unit_price="",
        cartly_subtotal="",
        app_subtotal="",
        app_pre_discount_subtotal="",
        cartly_service_fee_estimate="",
        app_service_fee="",
        app_delivery_fee="",
        app_discount="",
        app_tax="",
        cash_handling_fee_shown="",
        app_total="",
        payment_method="card",
        notes="",
    ):
        return {
            "basket_id": basket_id,
            "restaurant": restaurant,
            "location": "UAE / Dubai / Marina",
            "address_or_distance": "same address",
            "platform": platform,
            "payment_method": payment_method,
            "collected_at": "2026-12-01T10:00:00+04:00",
            "validated_at": "2026-12-01T11:00:00+04:00",
            "time_of_day": "morning",
            "item": item,
            "quantity": "1",
            "cartly_unit_price": cartly_unit_price,
            "app_unit_price": app_unit_price,
            "cartly_subtotal": cartly_subtotal,
            "app_subtotal": app_subtotal,
            "app_pre_discount_subtotal": app_pre_discount_subtotal,
            "cartly_service_fee_estimate": cartly_service_fee_estimate,
            "app_service_fee": app_service_fee,
            "app_delivery_fee": app_delivery_fee,
            "app_discount": app_discount,
            "app_tax": app_tax,
            "cash_handling_fee_shown": cash_handling_fee_shown,
            "app_total": app_total,
            "notes": notes,
        }


if __name__ == "__main__":
    unittest.main()
