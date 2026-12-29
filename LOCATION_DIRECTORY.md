# India-only birthplace directory

PRINCE ASTRO birthplace autocomplete is restricted to India:
- India LGD village source for official village names and administrative hierarchy where the API responds.
- GeoNames India-only local gazetteer (`IN.zip`) for populated places and administrative features, including indexed alternate names.
- Photon and Open-Meteo are used only when their returned country is India.
- LGD village coordinates are accepted only when the geocoder resolves them inside India; when a state is supplied, the fallback requires a state match instead of silently choosing a same-name village elsewhere.

## Build the India directory

GeoNames publishes the India country export at `https://download.geonames.org/export/dump/IN.zip` under CC BY 4.0.

1. Set `LOCATION_DB_PATH=/var/data/prince_astro_locations.sqlite3` on a service with persistent storage.
2. Run `python scripts/import_geonames.py` as a one-time import and periodically to refresh.
3. `/api/locations/search?q=...` returns India-only local matches.

The India dataset contains GeoNames populated-place and administrative features; it does not guarantee every officially recorded Indian village. LGD remains a separate village source and its live availability/schema must be verified. The autocomplete must not display non-India results.

Attribution: [GeoNames](https://www.geonames.org/), licensed under CC BY 4.0.
