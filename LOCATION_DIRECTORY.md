# Worldwide location directory

PRINCE ASTRO uses a layered birthplace search:
- GeoNames local gazetteer for worldwide populated places and administrative features.
- Existing Photon and Open-Meteo live search as fallbacks.
- India's Local Government Directory (LGD) source for official village hierarchy where its API responds.

## Build the worldwide local index

GeoNames publishes a daily worldwide export under CC BY 4.0. The importer downloads
`allCountries.zip`, indexes administrative (`A`) and populated-place (`P`)
features, and indexes alternate names from the export. The output database is large
and must not be committed to Git.

1. Attach a persistent disk to the Render service.
2. Set `LOCATION_DB_PATH=/var/data/prince_astro_locations.sqlite3`.
3. Run `python scripts/import_geonames.py` as a one-time job, then repeat periodically
   to refresh the daily source.
4. The API endpoint `/api/locations/search?q=...` returns up to 50 local matches.

GeoNames provides millions of place records, but it does not guarantee every village
or every country's administrative hierarchy. India LGD is a separate authoritative
source. Coverage and exact coordinates should be checked against the source datasets.

Attribution: [GeoNames](https://www.geonames.org/), licensed under CC BY 4.0.
