#!/usr/bin/env python3
"""Build a local searchable GeoNames gazetteer from the official daily dump.

Usage:
  python scripts/import_geonames.py
  LOCATION_DB_PATH=/var/data/prince_astro_locations.sqlite3 python scripts/import_geonames.py

Downloads GeoNames allCountries.zip (CC BY 4.0), then streams populated-place
and administrative features into SQLite with an FTS5 name/alternate-name index.
The generated database belongs on a persistent disk; do not commit it to Git.
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
import urllib.request
import zipfile
from pathlib import Path

URL = "https://download.geonames.org/export/dump/allCountries.zip"
DB_PATH = Path(os.environ.get("LOCATION_DB_PATH", "/var/data/prince_astro_locations.sqlite3"))
BATCH_SIZE = 5000


def main() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "allCountries.zip"
        request = urllib.request.Request(URL, headers={"User-Agent": "PRINCE-ASTRO location directory importer"})
        with urllib.request.urlopen(request, timeout=90) as response, archive.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                output.write(chunk)

        db = sqlite3.connect(DB_PATH)
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
            db.execute("DROP TABLE IF EXISTS locations_fts")
            db.execute("DROP TABLE IF EXISTS locations")
            db.execute("""
                CREATE TABLE locations (
                    geonameid INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    asciiname TEXT NOT NULL,
                    feature_code TEXT NOT NULL,
                    country_code TEXT,
                    admin1_code TEXT,
                    admin2_code TEXT,
                    latitude REAL NOT NULL,
                    longitude REAL NOT NULL,
                    population INTEGER NOT NULL DEFAULT 0
                )
            """)
            db.execute("""
                CREATE VIRTUAL TABLE locations_fts USING fts5(
                    geonameid UNINDEXED, names, tokenize='unicode61 remove_diacritics 2'
                )
            """)
            with zipfile.ZipFile(archive) as zipped:
                member = next(name for name in zipped.namelist() if name.endswith(".txt"))
                with zipped.open(member) as raw:
                    import io
                    reader = io.TextIOWrapper(raw, encoding="utf-8", errors="replace")
                    records = []
                    search_records = []
                    for line in reader:
                        fields = line.rstrip("\n").split("\t")
                        if len(fields) < 19 or fields[6] not in {"A", "P"}:
                            continue
                        try:
                            geonameid = int(fields[0])
                            latitude, longitude = float(fields[4]), float(fields[5])
                            population = int(fields[14] or 0)
                        except (ValueError, IndexError):
                            continue
                        records.append((
                            geonameid, fields[1], fields[2], fields[7], fields[8],
                            fields[10], fields[11], latitude, longitude, population
                        ))
                        names = " ".join((fields[1], fields[2], fields[3].replace(",", " ")))
                        search_records.append((geonameid, names))
                        if len(records) >= BATCH_SIZE:
                            db.executemany("INSERT OR REPLACE INTO locations VALUES (?,?,?,?,?,?,?,?,?,?)", records)
                            db.executemany("INSERT INTO locations_fts (geonameid,names) VALUES (?,?)", search_records)
                            db.commit()
                            records.clear()
                            search_records.clear()
                    if records:
                        db.executemany("INSERT OR REPLACE INTO locations VALUES (?,?,?,?,?,?,?,?,?,?)", records)
                        db.executemany("INSERT INTO locations_fts (geonameid,names) VALUES (?,?)", search_records)
                        db.commit()
            db.execute("CREATE INDEX IF NOT EXISTS idx_locations_name ON locations(name COLLATE NOCASE)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_locations_country ON locations(country_code)")
            db.commit()
        finally:
            db.close()
    print(f"GeoNames gazetteer imported to {DB_PATH}")


if __name__ == "__main__":
    main()
