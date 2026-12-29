from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any

DB_PATH = Path(os.environ.get("LOCATION_DB_PATH", "/var/data/prince_astro_locations.sqlite3"))


def search_location_directory(query: str, limit: int = 20) -> list[dict[str, Any]]:
    """Search the optional locally imported India-only GeoNames gazetteer.

    The database is populated by scripts/import_geonames.py. Missing data is
    treated as an empty result so the existing live geocoders remain available.
    """
    query = " ".join(query.split()).strip()
    if len(query) < 2 or not DB_PATH.is_file():
        return []
    limit = max(1, min(int(limit), 50))
    terms = [part for part in query.split() if part]
    # FTS5 phrase-prefix query; quote user input so punctuation cannot alter SQL.
    match = " AND ".join('"' + term.replace('"', '""') + '"*' for term in terms)
    try:
        with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=2) as db:
            rows = db.execute(
                """
                SELECT g.geonameid, g.name, g.asciiname, g.feature_code,
                       g.country_code, g.admin1_code, g.admin2_code,
                       g.latitude, g.longitude
                FROM locations_fts f
                JOIN locations g ON g.geonameid = f.geonameid
                WHERE locations_fts MATCH ? AND g.country_code = 'IN'
                ORDER BY
                  CASE WHEN lower(g.name) = lower(?) THEN 0
                       WHEN lower(g.name) LIKE lower(?) THEN 1 ELSE 2 END,
                  g.population DESC
                LIMIT ?
                """,
                (match, query, query + "%", limit),
            ).fetchall()
    except (sqlite3.Error, ValueError):
        return []
    return [
        {
            "name": row[1],
            "asciiname": row[2],
            "feature": row[3],
            "country_code": row[4],
            "admin1_code": row[5],
            "admin2_code": row[6],
            "latitude": row[7],
            "longitude": row[8],
            "source": "GeoNames local gazetteer",
        }
        for row in rows
    ]
