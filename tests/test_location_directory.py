import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import location_directory


class LocationDirectoryTests(unittest.TestCase):
    def test_search_returns_multiple_matching_populated_places(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "locations.sqlite3"
            with sqlite3.connect(path) as db:
                db.execute("""CREATE TABLE locations (
                    geonameid INTEGER PRIMARY KEY, name TEXT, asciiname TEXT,
                    feature_code TEXT, country_code TEXT, admin1_code TEXT,
                    admin2_code TEXT, latitude REAL, longitude REAL,
                    population INTEGER)""")
                db.execute("""CREATE VIRTUAL TABLE locations_fts USING fts5(
                    geonameid UNINDEXED, names)""")
                rows = [
                    (1, "Springfield", "Springfield", "PPL", "IN", "TS", "001", 17.8, 79.0, 100000),
                    (2, "Springfield", "Springfield", "PPL", "IN", "MH", "013", 19.1, 72.8, 150000),
                    (3, "Springfield", "Springfield", "PPL", "US", "IL", "001", 39.8, -89.6, 100000),
                ]
                db.executemany("INSERT INTO locations VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
                db.executemany("INSERT INTO locations_fts VALUES (?,?)", [(1, "Springfield"), (2, "Springfield"), (3, "Springfield")])
            with patch.object(location_directory, "DB_PATH", path):
                results = location_directory.search_location_directory("Spring")
            self.assertEqual(len(results), 2)
            self.assertEqual({item["admin1_code"] for item in results}, {"TS", "MH"})
            self.assertTrue(all(item["country_code"] == "IN" for item in results))

    def test_missing_database_is_safe(self):
        with patch.object(location_directory, "DB_PATH", Path("/nonexistent/locations.sqlite3")):
            self.assertEqual(location_directory.search_location_directory("village"), [])


if __name__ == "__main__":
    unittest.main()
