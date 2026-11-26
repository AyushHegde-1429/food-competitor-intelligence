import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

import api
import database
import main


class PipelineAndAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.original_admin_token = os.environ.get("CARTLY_ADMIN_TOKEN")
        os.environ["CARTLY_ADMIN_TOKEN"] = "test-admin-token"
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_food_competitor.db")
        database.DB_NAME = self.db_path
        database.create_database()

    def tearDown(self):
        if self.original_admin_token is None:
            os.environ.pop("CARTLY_ADMIN_TOKEN", None)
        else:
            os.environ["CARTLY_ADMIN_TOKEN"] = self.original_admin_token
        self.temp_dir.cleanup()

    def test_collection_run_records_success_and_failure(self):
        database.record_collection_run(
            platform="Talabat",
            country="UAE",
            city="Dubai",
            restaurant="McDonald's",
            location="Dubai Silicon Oasis",
            started_at="2025-01-01T00:00:00+00:00",
            completed_at="2025-01-01T00:05:00+00:00",
            duration_seconds=300,
            status="success",
            snapshot_id=42,
            items_collected=8,
            error_message=None,
        )
        database.record_collection_run(
            platform="Noon Food",
            country="UAE",
            city="Dubai",
            restaurant="McDonald's",
            location="Dubai Silicon Oasis",
            started_at="2025-01-01T00:10:00+00:00",
            completed_at="2025-01-01T00:11:00+00:00",
            duration_seconds=60,
            status="failed",
            snapshot_id=None,
            items_collected=0,
            error_message="timeout",
        )

        runs = database.get_collection_runs(limit=10)
        self.assertEqual(len(runs), 2)
        assert runs[0]["status"] in {"success", "failed"}

    def test_normalization_and_matching(self):
        self.assertEqual(
            database.normalize_item_name("9 Pcs Chicken McNuggets Medium Meal"),
            "9 pcs chicken mcnuggets medium meal",
        )
        self.assertEqual(
            database.normalize_item_name("Chicken Burger Meal"),
            "chicken burger meal",
        )
        self.assertNotEqual(
            database.normalize_item_name("Chicken Burger"),
            database.normalize_item_name("Chicken Burger Meal"),
        )

        canonical = database.ensure_canonical_item(
            restaurant="McDonald's",
            canonical_name="Chicken Burger",
            category="Burgers",
        )
        database.record_item_mapping(
            canonical_item_id=canonical["id"],
            platform="Talabat",
            platform_item_name="Chicken Burger",
            platform_item_name_normalized=database.normalize_item_name("Chicken Burger"),
            match_method="exact_normalized",
            confidence=1.0,
            status="confirmed",
        )

        self.assertTrue(database.match_item_names("Chicken Burger", "Talabat", "McDonald's"))

    def test_market_analysis_insufficient_data(self):
        report = database.get_market_analysis(days=30)
        self.assertEqual(report["status"], "insufficient_data")

    def _save_gap_snapshot(self, *, platform, location, collected_at, prices, delivery_fee, service_fee):
        items = [
            {"name": name, "price_aed": price}
            for name, price, available in prices
        ]
        menu_items = [
            {"name": name, "price_aed": price, "available": available}
            for name, price, available in prices
        ]
        return database.save_data({
            "platform": platform, "country": "UAE", "city": "Dubai",
            "restaurant": "Price Gap Cafe", "location": location, "rating": None,
            "delivery_fee_aed": delivery_fee, "service_fee_aed": service_fee,
            "discount_aed": None, "eta_minutes": None, "collected_at": collected_at,
            "items": items, "menu_items": menu_items,
        }, location=location)

    def test_price_gap_uses_exact_confirmed_mappings_and_is_location_isolated(self):
        now = datetime.now(timezone.utc)
        snapshots = [
            ("Talabat", now - timedelta(days=2), [("Burger", 10, True), ("Fries", 12, True), ("Soda", 5, True)]),
            ("Noon Food", now - timedelta(days=2), [("Burger", 12, True), ("Fries", 10, True), ("Soda", 5, True)]),
            ("Talabat", now - timedelta(minutes=5), [("Burger", 12, True), ("Fries", 10, True), ("Soda", 5, True), ("Review Only", 8, True), ("Candidate Only", 8, True), ("Unavailable", 15, False), ("Malformed", "bad-price", True)]),
            ("Noon Food", now - timedelta(minutes=4), [("Burger", 10, True), ("Fries", 12, True), ("Soda", 5, True), ("Review Only", 8, True), ("Candidate Only", 8, True), ("Unavailable", 15, False), ("Malformed", "bad-price", True)]),
        ]
        for platform, collected_at, prices in snapshots:
            self._save_gap_snapshot(
                platform=platform, location="Marina", collected_at=collected_at.isoformat(),
                prices=prices, delivery_fee=4 if platform == "Talabat" else 6,
                service_fee=1 if platform == "Talabat" else 2,
            )
        for platform, collected_at, prices in (
            ("Talabat", now - timedelta(minutes=3), [("Burger", 80, True), ("Fries", 90, True), ("Soda", 40, True)]),
            ("Noon Food", now - timedelta(minutes=2), [("Burger", 100, True), ("Fries", 70, True), ("Soda", 40, True)]),
        ):
            self._save_gap_snapshot(
                platform=platform, location="Deira", collected_at=collected_at.isoformat(),
                prices=prices, delivery_fee=10, service_fee=5,
            )

        for item_name, method, status in (
            ("Burger", "exact_normalized", "confirmed"),
            ("Fries", "exact_normalized", "confirmed"),
            ("Soda", "exact_normalized", "confirmed"),
            ("Review Only", "manual_review", "confirmed"),
            ("Candidate Only", "deterministic_rule", "candidate"),
            ("Unavailable", "exact_normalized", "confirmed"),
            ("Malformed", "exact_normalized", "confirmed"),
        ):
            canonical = database.ensure_canonical_item(restaurant="Price Gap Cafe", canonical_name=item_name)
            for platform in ("Talabat", "Noon Food"):
                database.record_item_mapping(
                    canonical_item_id=canonical["id"], platform=platform,
                    platform_item_name=item_name, match_method=method, status=status,
                )

        report = database.get_price_gap_analysis(
            restaurant="Price Gap Cafe", country="UAE", city="Dubai", location="Marina",
            platform_a="Talabat", platform_b="Noon Food",
        )

        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["summary"]["comparable_item_count"], 3)
        self.assertEqual(report["summary"]["median_absolute_price_gap"], 2)
        self.assertEqual(report["summary"]["p90_absolute_price_gap"], 2)
        self.assertEqual(report["summary"]["items_over_5_percent_more_expensive"], 2)
        self.assertEqual(report["summary"]["items_over_10_percent_more_expensive"], 2)
        self.assertEqual(report["summary"]["platform_a_cheaper_count"], 1)
        self.assertEqual(report["summary"]["platform_b_cheaper_count"], 1)
        self.assertEqual(report["summary"]["equal_price_count"], 1)
        self.assertIsNone(report["summary"]["platform_winner"])
        self.assertEqual(report["fee_comparison"]["latest"]["delivery_fee_difference_a_minus_b"], -2)
        self.assertEqual(report["fee_comparison"]["latest"]["service_fee_difference_a_minus_b"], -1)
        self.assertEqual(report["historical_cheapest_changes"]["changes"], 2)
        self.assertEqual(report["historical_cheapest_changes"]["observation_transitions"], 3)
        self.assertEqual({item["canonical_name"] for item in report["latest_comparison"]["items"]}, {"Burger", "Fries", "Soda"})

    def test_price_gap_reports_insufficient_data_without_mappings(self):
        report = database.get_price_gap_analysis(
            restaurant="Missing Cafe", country="UAE", city="Dubai", location="Marina",
            platform_a="Talabat", platform_b="Noon Food",
        )
        self.assertEqual(report["status"], "insufficient_data")
        self.assertIsNone(report["summary"]["median_absolute_price_gap"])
        self.assertIsNone(report["summary"]["platform_winner"])

    def test_collection_health_and_overall_report_summarize_real_findings(self):
        now = datetime.now(timezone.utc)
        timestamp = now.isoformat()
        for _ in range(3):
            database.record_collection_run(
                platform="TestPlatform", country="UAE", city="Dubai", restaurant="Retry Cafe",
                location="Marina", started_at=timestamp, completed_at=timestamp, duration_seconds=3,
                status="failed", snapshot_id=None, items_collected=0, error_message="timeout",
            )
        database.record_collection_run(
            platform="TestPlatform", country="UAE", city="Dubai", restaurant="Empty Cafe",
            location="Marina", started_at=timestamp, completed_at=timestamp, duration_seconds=2,
            status="success", snapshot_id=None, items_collected=0, error_message=None,
        )
        for days_ago in range(1, 7):
            snapshot_id = database.conn_execute(
                "INSERT INTO restaurant_snapshots(platform,country,city,restaurant,location,collected_at) VALUES (?,?,?,?,?,?)",
                ("TestPlatform", "UAE", "Dubai", "Drop Cafe", "Marina", (now - timedelta(days=days_ago)).isoformat()),
            ).lastrowid
            count = 2 if days_ago == 1 else 6
            for item_index in range(count):
                database.conn_execute(
                    "INSERT INTO menu_items(snapshot_id,item_name,price_aed) VALUES (?,?,?)",
                    (snapshot_id, f"Item {item_index}", 10),
                )
        database.conn_execute(
            "INSERT INTO restaurant_snapshots(platform,country,city,restaurant,location,collected_at) VALUES (?,?,?,?,?,?)",
            ("TestPlatform", "UAE", "Dubai", "Stale Cafe", "Marina", (now - timedelta(days=40)).isoformat()),
        )
        database.record_collection_run(
            platform="Talabat", country="UAE", city="Dubai", restaurant="KFC",
            location="Dubai Silicon Oasis", started_at=timestamp, completed_at=timestamp,
            duration_seconds=4, status="success", snapshot_id=None, items_collected=5, error_message=None,
        )

        report = database.get_collection_health_report(restaurant="Retry Cafe")
        all_health = database.get_collection_health_report()
        overall = database.get_overall_health_report()

        self.assertEqual(report["failed_runs"], 3)
        self.assertEqual(report["failure_rate"], 1)
        self.assertIn("repeated_collection_failures", {finding["issue_type"] for finding in report["issues"]})
        all_issue_types = {finding["issue_type"] for finding in all_health["issues"]}
        self.assertIn("empty_successful_collection", all_issue_types)
        self.assertIn("sudden_item_count_drop", all_issue_types)
        self.assertIn("stale_snapshot", all_issue_types)
        self.assertIn("partial_platform_coverage", all_issue_types)
        self.assertEqual(overall["status"], "unhealthy")
        self.assertGreater(overall["total_checks"], 0)
        self.assertGreater(overall["errors"], 0)

    def test_new_and_existing_health_and_matching_api_routes(self):
        with TestClient(api.app, headers={"X-Admin-Token": "test-admin-token"}) as client:
            query = {
                "restaurant": "API Cafe", "country": "UAE", "city": "Dubai",
                "location": "Marina", "platform_a": "Talabat", "platform_b": "Noon Food",
            }
            no_data = client.get("/price-gap-analysis", params=query)
            self.assertEqual(no_data.status_code, 200)
            self.assertEqual(no_data.json()["status"], "insufficient_data")
            empty_collection = client.get("/collection-health")
            self.assertEqual(empty_collection.status_code, 200)
            self.assertEqual(empty_collection.json()["status"], "warning")
            empty_health = client.get("/health-report")
            self.assertEqual(empty_health.status_code, 200)
            self.assertEqual(empty_health.json()["status"], "warning")
            self.assertEqual(client.get("/data-quality").status_code, 200)
            self.assertEqual(client.get("/item-matching/evaluation", params={"true_positives": 1}).status_code, 200)
            self.assertEqual(client.get("/item-match-candidates", params=query).status_code, 200)

            collected_at = datetime.now(timezone.utc).isoformat()
            for platform, items in (
                ("Talabat", [("Chicken Burger", 10, True), ("Fries", 5, True), ("Crispy Wrap Special", 12, True)]),
                ("Noon Food", [("Chicken Burger", 12, True), ("Fries", 5, True), ("Special Crispy Wrap", 13, True)]),
            ):
                self._save_gap_snapshot(
                    platform=platform, location="Marina", collected_at=collected_at, prices=items,
                    delivery_fee=4, service_fee=1,
                )
            for item_name in ("Chicken Burger", "Fries"):
                canonical_gap_item = database.ensure_canonical_item(
                    restaurant="Price Gap Cafe", canonical_name=item_name
                )
                for platform in ("Talabat", "Noon Food"):
                    database.record_item_mapping(
                        canonical_item_id=canonical_gap_item["id"], platform=platform,
                        platform_item_name=item_name, match_method="exact_normalized", status="confirmed",
                    )
            gap_query = {**query, "restaurant": "Price Gap Cafe"}
            measured = client.get("/price-gap-analysis", params=gap_query)
            self.assertEqual(measured.status_code, 200, measured.text)
            self.assertEqual(measured.json()["summary"]["comparable_item_count"], 2)
            self.assertIsNone(measured.json()["summary"]["platform_winner"])

            candidates_response = client.get("/item-match-candidates", params=gap_query)
            self.assertEqual(candidates_response.status_code, 200, candidates_response.text)
            candidates = candidates_response.json()
            self.assertEqual(len(candidates), 1, candidates)
            candidate = candidates[0]
            reviewed_candidate = client.post("/item-match-candidates/review", json={
                "restaurant": "Price Gap Cafe", "country": "UAE", "city": "Dubai", "location": "Marina",
                "platform_a": candidate["platform_a"], "item_a": candidate["item_a"],
                "platform_b": candidate["platform_b"], "item_b": candidate["item_b"],
                "status": "confirmed",
            })
            self.assertEqual(reviewed_candidate.status_code, 200, reviewed_candidate.text)
            self.assertEqual(client.get("/item-match-candidates", params=gap_query).json(), [])

            run_time = datetime.now(timezone.utc).isoformat()
            for _ in range(3):
                database.record_collection_run(
                    platform="TestPlatform", country="UAE", city="Dubai", restaurant="API Health Cafe",
                    location="Marina", started_at=run_time, completed_at=run_time, duration_seconds=1,
                    status="failed", snapshot_id=None, items_collected=0, error_message="timeout",
                )
            health_response = client.get("/collection-health", params={"restaurant": "API Health Cafe"})
            self.assertEqual(health_response.status_code, 200, health_response.text)
            self.assertEqual(health_response.json()["failed_runs"], 3)
            self.assertEqual(health_response.json()["status"], "unhealthy")
            self.assertEqual(client.get("/health-report").json()["status"], "unhealthy")

            canonical = database.ensure_canonical_item(restaurant="API Cafe", canonical_name="Burger")
            mapping = database.record_item_mapping(
                canonical_item_id=canonical["id"], platform="Talabat", platform_item_name="Burger",
                match_method="exact_normalized", status="confirmed",
            )
            self.assertEqual(client.get("/item-matches").status_code, 200)
            review = client.post(
                "/item-matches/manual-review", params={"mapping_id": mapping["id"]},
                json={"status": "rejected", "match_method": "manual", "confidence": 1},
            )
            self.assertEqual(review.status_code, 200, review.text)

    def test_data_quality_report_detects_problems(self):
        database.conn_execute(
            "INSERT INTO restaurant_snapshots(platform, country, city, restaurant, location, collected_at, delivery_fee_aed, service_fee_aed, discount_aed, eta_minutes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("Talabat", "UAE", "Dubai", "McDonald's", "Dubai Silicon Oasis", "", -5, 2, 0, "20 mins"),
        )
        database.conn_execute(
            "INSERT INTO menu_items(snapshot_id, item_name, price_aed, category, available) VALUES (?, ?, ?, ?, ?)",
            (1, "Bad Item", 0, "Meals", 1),
        )

        report = database.get_data_quality_report()
        self.assertTrue(any(issue["type"] == "missing_collection_timestamp" for issue in report["issues"]))
        self.assertTrue(any(issue["type"] == "invalid_price" for issue in report["issues"]))
        self.assertEqual(report["total_checks"], len(report["checks_run"]))
        self.assertGreaterEqual(report["errors"], 2)
        self.assertEqual(report["issue_breakdown_by_type"]["invalid_price"], 1)
        self.assertIn("McDonald's", report["affected_restaurants"])
        overall = database.get_overall_health_report()
        self.assertEqual(overall["status"], "unhealthy")
        self.assertGreaterEqual(overall["errors"], report["errors"])

    def test_evaluation_metrics(self):
        metrics = database.evaluate_item_mapping_results(
            true_positives=10,
            false_positives=2,
            false_negatives=3,
        )
        self.assertAlmostEqual(metrics["precision"], 0.8333333333333334)
        self.assertAlmostEqual(metrics["recall"], 0.7692307692307693)
        self.assertAlmostEqual(metrics["f1"], 0.8)

    def test_labelled_item_pair_evaluation_uses_exact_normalized_matching(self):
        pairs = [
            {
                "restaurant": "Test Cafe", "location": "Downtown",
                "platform_a": "Talabat", "item_a": "Chicken & Fries",
                "platform_b": "Noon Food", "item_b": "Chicken and Fries",
                "expected_match": True,
            },
            {
                "restaurant": "Test Cafe", "location": "Downtown",
                "platform_a": "Talabat", "item_a": "Chicken Burger",
                "platform_b": "Noon Food", "item_b": "Chicken Burger",
                "expected_match": False,
            },
            {
                "restaurant": "Test Cafe", "location": "Downtown",
                "platform_a": "Talabat", "item_a": "Crispy Chicken Burger",
                "platform_b": "Noon Food", "item_b": "Chicken Burger",
                "expected_match": True,
            },
        ]

        evaluation = database.evaluate_labelled_item_pairs(pairs)

        self.assertEqual(evaluation["sample_count"], 3)
        self.assertEqual(evaluation["true_positives"], 1.0)
        self.assertEqual(evaluation["false_positives"], 1.0)
        self.assertEqual(evaluation["false_negatives"], 1.0)
        self.assertEqual(evaluation["precision"], 0.5)
        self.assertEqual(evaluation["recall"], 0.5)
        self.assertEqual(evaluation["f1"], 0.5)

    def test_cli_evaluates_a_real_labelled_json_dataset(self):
        dataset_path = os.path.join(self.temp_dir.name, "labels.json")
        with open(dataset_path, "w", encoding="utf-8") as file:
            json.dump({"pairs": [{
                "restaurant": "Test Cafe", "location": "Downtown",
                "platform_a": "Talabat", "item_a": "Chicken Burger",
                "platform_b": "Noon Food", "item_b": "Chicken-Burger",
                "expected_match": True,
            }]}, file)
        output = io.StringIO()

        with patch("sys.argv", ["main.py", "--evaluate-item-matches", dataset_path]), patch("sys.stdout", output):
            self.assertEqual(main.main(), 0)

        evaluation = json.loads(output.getvalue())
        self.assertEqual(evaluation["sample_count"], 1)
        self.assertEqual(evaluation["true_positives"], 1)

    def test_candidate_generation_does_not_create_mappings(self):
        collected_at = "2025-01-01T12:00:00+00:00"
        for platform, item_name in (("Talabat", "Crispy Chicken Burger"), ("Noon Food", "Chicken Burger Crispy")):
            database.save_data({
                "platform": platform, "country": "UAE", "city": "Dubai",
                "restaurant": "Test Cafe", "location": "Downtown", "rating": None,
                "delivery_fee_aed": None, "service_fee_aed": None, "discount_aed": None,
                "eta_minutes": None, "collected_at": collected_at,
                "items": [{"name": item_name, "price_aed": 20}],
                "menu_items": [{"name": item_name, "price_aed": 20}],
            })

        candidates = database.generate_item_match_candidates(
            restaurant="Test Cafe", country="UAE", city="Dubai", location="Downtown"
        )

        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["status"], "candidate")
        self.assertEqual(candidates[0]["name_similarity"], 1.0)
        conn = database.sqlite3.connect(database.DB_NAME)
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM item_mappings").fetchone()[0], 0)
        finally:
            conn.close()

        reviewed = database.review_item_match_candidate(
            restaurant="Test Cafe", country="UAE", city="Dubai", location="Downtown",
            platform_a=candidates[0]["platform_a"], item_a=candidates[0]["item_a"],
            platform_b=candidates[0]["platform_b"], item_b=candidates[0]["item_b"],
            status="confirmed",
        )
        self.assertEqual(reviewed["status"], "confirmed")
        self.assertEqual(database.generate_item_match_candidates(
            restaurant="Test Cafe", country="UAE", city="Dubai", location="Downtown"
        ), [])
        conn = database.sqlite3.connect(database.DB_NAME)
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM item_mappings WHERE status = 'confirmed'").fetchone()[0], 2)
        finally:
            conn.close()

    def test_rejected_candidate_is_not_suggested_again(self):
        for platform, item_name in (("Talabat", "Spicy Chicken Wrap"), ("Noon Food", "Chicken Wrap Spicy")):
            database.save_data({
                "platform": platform, "country": "UAE", "city": "Dubai",
                "restaurant": "Reject Test Cafe", "location": "Downtown", "rating": None,
                "delivery_fee_aed": None, "service_fee_aed": None, "discount_aed": None,
                "eta_minutes": None, "collected_at": "2025-01-01T12:00:00+00:00",
                "items": [{"name": item_name, "price_aed": 18}],
                "menu_items": [{"name": item_name, "price_aed": 18}],
            })
        candidate = database.generate_item_match_candidates(
            restaurant="Reject Test Cafe", country="UAE", city="Dubai", location="Downtown"
        )[0]

        reviewed = database.review_item_match_candidate(
            restaurant="Reject Test Cafe", country="UAE", city="Dubai", location="Downtown",
            platform_a=candidate["platform_a"], item_a=candidate["item_a"],
            platform_b=candidate["platform_b"], item_b=candidate["item_b"],
            status="rejected",
        )

        self.assertEqual(reviewed["status"], "rejected")
        self.assertEqual(database.generate_item_match_candidates(
            restaurant="Reject Test Cafe", country="UAE", city="Dubai", location="Downtown"
        ), [])

    def test_quality_issues_include_required_structure_and_detect_menu_duplicates(self):
        database.conn_execute(
            "INSERT INTO restaurant_snapshots(platform, country, city, restaurant, location, collected_at, delivery_fee_aed) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("Talabat", "UAE", "Dubai", "Test Cafe", "", "2025-01-01T12:00:00+00:00", -1),
        )
        database.conn_execute(
            "INSERT INTO menu_items(snapshot_id, item_name, price_aed) VALUES (?, ?, ?)",
            (1, "Chicken Burger", 20),
        )
        database.conn_execute(
            "INSERT INTO menu_items(snapshot_id, item_name, price_aed) VALUES (?, ?, ?)",
            (1, "Chicken-Burger", 20),
        )

        report = database.get_data_quality_report()
        issue_types = {issue["issue_type"] for issue in report["issues"]}

        self.assertIn("invalid_identity", issue_types)
        self.assertIn("duplicate_normalized_item", issue_types)
        self.assertIn("impossible_fee", issue_types)
        for issue in report["issues"]:
            for field in ("status", "severity", "restaurant", "platform", "location", "snapshot_id", "issue_type", "message"):
                self.assertIn(field, issue)

    def test_quality_report_detects_empty_malformed_stale_and_partial_data(self):
        for index in range(6):
            snapshot_id = database.conn_execute(
                "INSERT INTO restaurant_snapshots(platform, country, city, restaurant, location, collected_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("Talabat", "UAE", "Dubai", "Quality Test Cafe", "Downtown", f"2025-01-0{index + 1}T12:00:00+00:00"),
            ).lastrowid
            item_count = 6 if index < 5 else 2
            for item_index in range(item_count):
                database.conn_execute(
                    "INSERT INTO menu_items(snapshot_id, item_name, price_aed) VALUES (?, ?, ?)",
                    (snapshot_id, f"Menu Item {item_index}", 10),
                )

        empty_snapshot_id = database.conn_execute(
            "INSERT INTO restaurant_snapshots(platform, country, city, restaurant, location, collected_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("Noon Food", "UAE", "Dubai", "Quality Test Cafe", "Downtown", "2025-01-07T12:00:00+00:00"),
        ).lastrowid
        malformed_snapshot_id = database.conn_execute(
            "INSERT INTO restaurant_snapshots(platform, country, city, restaurant, location, collected_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("Talabat", "UAE", "Dubai", "Malformed Test Cafe", "Downtown", "2025-01-07T12:00:00+00:00"),
        ).lastrowid
        database.conn_execute(
            "INSERT INTO menu_items(snapshot_id, item_name, price_aed) VALUES (?, ?, ?)",
            (malformed_snapshot_id, "", "bad-price"),
        )
        for status in ("failed", "partial"):
            database.record_collection_run(
                platform="Talabat", country="UAE", city="Dubai", restaurant="Quality Test Cafe",
                location="Downtown", started_at="2025-01-08T12:00:00+00:00",
                completed_at="2025-01-08T12:01:00+00:00", duration_seconds=60,
                status=status, snapshot_id=None, items_collected=0, error_message=None,
            )

        report = database.get_data_quality_report()
        issue_types = {issue["issue_type"] for issue in report["issues"]}

        self.assertIn("empty_menu", issue_types)
        self.assertIn("malformed_collection_result", issue_types)
        self.assertIn("extreme_item_count_change", issue_types)
        self.assertIn("stale_snapshot", issue_types)
        self.assertIn("failed_collection_run", issue_types)
        self.assertIn("partial_collection_run", issue_types)

    def test_checkout_feedback_and_saved_basket_foundation(self):
        feedback = database.record_checkout_feedback(
            platform="Talabat",
            restaurant="McDonald's",
            location="Dubai Silicon Oasis",
            cartly_known_total=26.50,
            actual_checkout_total=26.50,
            difference=0.0,
            difference_percentage=0.0,
            reason="matched",
        )
        self.assertEqual(feedback["classification"], "matched")

        summary = database.get_checkout_feedback_summary()
        self.assertEqual(summary["status"], "ok")
        self.assertEqual(summary["sample_count"], 1)

        basket_id = database.save_basket(
            basket_name="Lunch",
            restaurant="McDonald's",
            country="UAE",
            city="Dubai",
            location="Dubai Silicon Oasis",
            items=[{"name": "Big Mac Meal", "quantity": 1}],
        )
        self.assertIsInstance(basket_id, int)

        updated = database.update_basket(
            basket_id=basket_id,
            items=[{"name": "Big Mac Meal", "quantity": 2}],
            alert_threshold_pct=10,
            alert_direction="lower",
        )
        self.assertEqual(updated["alert_threshold_pct"], 10)

        deleted = database.delete_basket(basket_id=basket_id)
        self.assertTrue(deleted["deleted"])

    def test_restaurant_parity_summary(self):
        database.conn_execute(
            "INSERT INTO restaurant_snapshots(platform, country, city, restaurant, location, collected_at, delivery_fee_aed, service_fee_aed, eta_minutes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("Talabat", "UAE", "Dubai", "McDonald's", "Dubai Silicon Oasis", "2025-01-01T12:00:00+00:00", 5.0, 0.0, "20 mins"),
        )
        database.conn_execute(
            "INSERT INTO restaurant_snapshots(platform, country, city, restaurant, location, collected_at, delivery_fee_aed, service_fee_aed, eta_minutes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("Noon Food", "UAE", "Dubai", "McDonald's", "Dubai Silicon Oasis", "2025-01-01T12:05:00+00:00", 6.0, 0.0, "25 mins"),
        )
        database.conn_execute(
            "INSERT INTO menu_items(snapshot_id, item_name, price_aed, available) VALUES (?, ?, ?, ?)",
            (1, "Big Mac Meal", 28.0, 1),
        )
        database.conn_execute(
            "INSERT INTO menu_items(snapshot_id, item_name, price_aed, available) VALUES (?, ?, ?, ?)",
            (1, "Fries", 9.0, 1),
        )
        database.conn_execute(
            "INSERT INTO menu_items(snapshot_id, item_name, price_aed, available) VALUES (?, ?, ?, ?)",
            (2, "Big Mac Meal", 32.0, 1),
        )
        database.conn_execute(
            "INSERT INTO menu_items(snapshot_id, item_name, price_aed, available) VALUES (?, ?, ?, ?)",
            (2, "Fries", 10.0, 1),
        )
        database.conn_execute(
            "INSERT INTO menu_items(snapshot_id, item_name, price_aed, available) VALUES (?, ?, ?, ?)",
            (2, "Cheese Burger", 14.0, 1),
        )

        report = database.get_restaurant_parity(
            restaurant="McDonald's",
            country="UAE",
            city="Dubai",
            location="Dubai Silicon Oasis",
        )
        self.assertIn("summary", report)
        self.assertIn("price_mismatches", report)
        self.assertIn("limitations", report)

    def test_observation_tables_and_canonical_sync(self):
        database.save_data({
            "platform": "Talabat",
            "country": "UAE",
            "city": "Dubai",
            "restaurant": "McDonald's",
            "location": "Dubai Silicon Oasis",
            "rating": 4.5,
            "delivery_fee_aed": 7.0,
            "service_fee_aed": 1.0,
            "discount_aed": 0.0,
            "eta_minutes": "20 mins",
            "restaurant_status": "open",
            "busy_status": "normal",
            "store_open": True,
            "promotion_text": "2 for 1",
            "promotion_type": "deal",
            "raw_status": "open",
            "items": [{"name": "Big Mac Meal", "price_aed": 28.5}],
            "menu_items": [{
                "name": "Big Mac Meal",
                "price_aed": 28.5,
                "category": "Meals",
                "available": True,
                "platform_item_id": "talabat-1",
            }],
        }, location="Dubai Silicon Oasis")

        snapshot_id = 1
        fee = database.record_fee_observation(
            snapshot_id=snapshot_id,
            platform="Talabat",
            restaurant="McDonald's",
            country="UAE",
            city="Dubai",
            location="Dubai Silicon Oasis",
            delivery_fee_aed=7.0,
            service_fee_aed=1.0,
            discount_aed=0.0,
            collected_at="2025-01-02T10:05:00+00:00",
        )
        availability = database.record_availability_observation(
            snapshot_id=snapshot_id,
            platform="Talabat",
            restaurant="McDonald's",
            item_name="Big Mac Meal",
            available=True,
            category="Meals",
            collected_at="2025-01-02T10:05:00+00:00",
        )
        promotion = database.record_promotion_observation(
            snapshot_id=snapshot_id,
            platform="Talabat",
            restaurant="McDonald's",
            location="Dubai Silicon Oasis",
            promotion_text="2 for 1",
            promotion_type="deal",
            discount_aed=2.0,
            collected_at="2025-01-02T10:05:00+00:00",
        )

        self.assertIsNotNone(fee["id"])
        self.assertIsNotNone(availability["id"])
        self.assertIsNotNone(promotion["id"])

        result = database.sync_canonical_items_from_snapshots(
            restaurant="McDonald's",
            country="UAE",
            city="Dubai",
            location="Dubai Silicon Oasis",
        )
        self.assertGreaterEqual(result["canonical_items_created"], 1)
        self.assertGreaterEqual(len(result["mappings_created"]), 1)

    def test_history_and_list_endpoints_enforce_bounded_limits(self):
        now = datetime.now(timezone.utc)
        for minute in range(3):
            collected_at = (now - timedelta(minutes=minute)).isoformat()
            database.save_data({
                "platform": "Talabat", "country": "UAE", "city": "Dubai",
                "restaurant": "Limit Cafe", "location": "Marina", "rating": None,
                "delivery_fee_aed": None, "service_fee_aed": None, "discount_aed": None,
                "eta_minutes": None, "collected_at": collected_at,
                "items": [{"name": "Burger", "price_aed": 10 + minute}],
                "menu_items": [{"name": "Burger", "price_aed": 10 + minute}],
            })
        database.save_data({
            "platform": "Talabat", "country": "UAE", "city": "Dubai",
            "restaurant": "Limit Cafe", "location": "Deira", "rating": None,
            "delivery_fee_aed": None, "service_fee_aed": None, "discount_aed": None,
            "eta_minutes": None, "collected_at": (now + timedelta(minutes=1)).isoformat(),
            "items": [{"name": "Burger", "price_aed": 999}],
            "menu_items": [{"name": "Burger", "price_aed": 999}],
        })

        for basket_name in ("Lunch", "Dinner"):
            database.save_basket(
                basket_name=basket_name, restaurant="Limit Cafe", country="UAE",
                city="Dubai", location="Marina", items=[{"name": "Burger", "quantity": 1}],
            )

        canonical = database.ensure_canonical_item(restaurant="Limit Cafe", canonical_name="Burger")
        for platform in ("Talabat", "Noon Food"):
            database.record_item_mapping(
                canonical_item_id=canonical["id"], platform=platform,
                platform_item_name=f"Burger {platform}", status="confirmed",
            )
        snapshot_id = database.save_data({
            "platform": "Talabat", "country": "UAE", "city": "Dubai",
            "restaurant": "Snapshot Limit Cafe", "location": "Marina", "rating": None,
            "delivery_fee_aed": None, "service_fee_aed": None, "discount_aed": None,
            "eta_minutes": None, "items": [
                {"name": "Burger", "price_aed": 10}, {"name": "Fries", "price_aed": 5},
            ],
            "menu_items": [],
        })
        analytics = database.get_analytics(limit=1)
        self.assertEqual(len(analytics["cheapest_platform_by_item"]), 1)
        self.assertIn("cheapest_platform_by_item", analytics["truncated_sections"])

        with TestClient(api.app, headers={"X-Admin-Token": "test-admin-token"}) as client:
            history = client.get("/history", params={
                "restaurant": "Limit Cafe", "item": "Burger", "country": "UAE",
                "city": "Dubai", "location": "Marina", "days": 30, "limit": 1,
            })
            self.assertEqual(history.status_code, 200)
            self.assertEqual(len(history.json()), 1)
            complete_history = client.get("/history", params={
                "restaurant": "Limit Cafe", "item": "Burger", "country": "UAE",
                "city": "Dubai", "location": "Marina", "days": 30, "limit": 10,
            })
            self.assertEqual([row["price"] for row in complete_history.json()], [12, 11, 10])
            self.assertEqual(client.get("/history", params={
                "restaurant": "Limit Cafe", "item": "Burger",
            }).status_code, 422)
            self.assertEqual(client.get("/history", params={
                "restaurant": "Limit Cafe", "item": "Burger", "country": "UAE",
                "city": "Dubai", "location": "Marina", "limit": 1001,
            }).status_code, 422)

            basket_list = client.get("/saved-baskets", params={"limit": 1})
            self.assertEqual(basket_list.status_code, 200)
            self.assertEqual(len(basket_list.json()), 1)
            self.assertEqual(client.get("/saved-baskets", params={"limit": 501}).status_code, 422)

            matches = client.get("/item-matches", params={"limit": 1})
            self.assertEqual(matches.status_code, 200)
            self.assertEqual(len(matches.json()), 1)
            self.assertEqual(client.get("/item-matches", params={"limit": 501}).status_code, 422)
            parity_response = client.get("/restaurant-parity", params={
                "restaurant": "Limit Cafe", "country": "UAE", "city": "Dubai",
                "location": "Marina", "limit": 1,
            })
            self.assertEqual(parity_response.status_code, 200)
            self.assertEqual(parity_response.json()["limit"], 1)
            self.assertEqual(client.get("/restaurant-parity", params={
                "restaurant": "Limit Cafe", "country": "UAE", "city": "Dubai",
                "location": "Marina", "limit": 501,
            }).status_code, 422)
            self.assertEqual(client.get("/compare-menu", params={
                "restaurant": "Limit Cafe", "country": "UAE", "city": "Dubai",
                "location": "Marina", "item_limit": 501,
            }).status_code, 422)
            analytics_response = client.get("/analytics", params={"limit": 1})
            self.assertEqual(analytics_response.status_code, 200)
            self.assertEqual(analytics_response.json()["limit"], 1)
            self.assertEqual(client.get("/analytics", params={"limit": 1001}).status_code, 422)
            snapshot = client.get(f"/snapshots/{snapshot_id}", params={"item_limit": 1})
            self.assertEqual(snapshot.status_code, 200)
            self.assertEqual(len(snapshot.json()["items"]), 1)
            self.assertTrue(snapshot.json()["items_truncated"])
            self.assertEqual(client.get(
                f"/snapshots/{snapshot_id}", params={"item_limit": 5001},
            ).status_code, 422)

    def test_history_uses_canonical_restaurant_alias_identity(self):
        snapshot_id = database.conn_execute(
            "INSERT INTO restaurant_snapshots "
            "(platform, country, city, restaurant, location, collected_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("Talabat", "UAE", "Dubai", "Saravana Bhavan", "Marina", datetime.now().isoformat()),
        ).lastrowid
        database.conn_execute(
            "INSERT INTO item_prices(snapshot_id, item_name, price_aed) VALUES (?, ?, ?)",
            (snapshot_id, "Burger", 15),
        )

        history = database.get_price_history(
            restaurant="Saravanaa Bhavan", item="Burger", country="UAE", city="Dubai",
            location="Marina", platform="Talabat",
        )

        self.assertEqual([row["price"] for row in history], [15])


if __name__ == "__main__":
    unittest.main()
