import importlib
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import database
import api
import main


class DatabasePathTests(unittest.TestCase):
    def setUp(self):
        self.original_database_path = database.DB_NAME

    def tearDown(self):
        database.DB_NAME = self.original_database_path

    def test_environment_path_is_used_for_initialization_and_connections(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = os.path.join(temp_dir, "configured.sqlite")
            with patch.dict(os.environ, {"CARTLY_DB_PATH": db_path}):
                importlib.reload(database)
                try:
                    self.assertEqual(database.DB_NAME, db_path)
                    api.initialize_database()
                    self.assertTrue(os.path.exists(db_path))
                    conn = sqlite3.connect(db_path)
                    try:
                        conn.execute(
                            "INSERT INTO collection_runs "
                            "(platform, country, city, restaurant, started_at, status) "
                            "VALUES (?, ?, ?, ?, ?, ?)",
                            ("Test", "UAE", "Dubai", "Path Cafe", "2025-01-01", "success"),
                        )
                        conn.commit()
                    finally:
                        conn.close()

                    runs = database.get_collection_runs()
                    self.assertEqual(runs[0]["restaurant"], "Path Cafe")
                    self.assertEqual(api.item_matches(limit=1), [])
                    with patch("sys.argv", ["main.py", "--production-report"]), \
                            patch("production_report.generate_production_validation_report", return_value={}) as generate:
                        self.assertEqual(main.main(), 0)
                    self.assertEqual(generate.call_args.kwargs["database_path"], db_path)
                finally:
                    database.DB_NAME = self.original_database_path

    def test_default_path_remains_the_relative_legacy_filename(self):
        with patch.dict(os.environ):
            os.environ.pop("CARTLY_DB_PATH", None)
            importlib.reload(database)
            try:
                self.assertEqual(database.DB_NAME, "food_competitor.db")
            finally:
                database.DB_NAME = self.original_database_path

    def test_empty_database_path_environment_uses_legacy_default(self):
        with patch.dict(os.environ, {"CARTLY_DB_PATH": ""}):
            importlib.reload(database)
            try:
                self.assertEqual(database.DB_NAME, "food_competitor.db")
            finally:
                database.DB_NAME = self.original_database_path

    def test_initialization_preserves_historical_records(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database.DB_NAME = os.path.join(temp_dir, "history.sqlite")
            database.create_database()
            conn = sqlite3.connect(database.DB_NAME)
            try:
                conn.execute(
                    "INSERT INTO collection_runs "
                    "(platform, country, city, restaurant, started_at, status) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    ("Test", "UAE", "Dubai", "History Cafe", "2024-01-01", "success"),
                )
                conn.commit()
            finally:
                conn.close()

            database.create_database()

            conn = sqlite3.connect(database.DB_NAME)
            try:
                rows = conn.execute(
                    "SELECT restaurant, started_at, status FROM collection_runs"
                ).fetchall()
            finally:
                conn.close()
            self.assertEqual(
                rows,
                [("History Cafe", "2024-01-01", "success")],
            )


if __name__ == "__main__":
    unittest.main()