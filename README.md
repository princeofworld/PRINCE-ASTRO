# PRINCE ASTRO 👑

A Hindi-first astrology website starter with an original dark-and-gold visual identity.

## Features

- Responsive landing page and Hindi-first UI
- Birth-chart form connected to a FastAPI endpoint
- Sidereal planetary longitudes using Swiss Ephemeris with Lahiri ayanamsha
- Ascendant, Moon sign, nakshatra/pada, tithi, planetary positions and house cusps
- Daily 12-sign forecast generated from sidereal Moon and Sun transits

## Run locally

Use Python 3.11 or newer:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Open http://127.0.0.1:8000. API health check: `/api/health`.

## Birth location inputs

Enter the birthplace as a city/region name. The API resolves approximate coordinates through OpenStreetMap Nominatim and derives the IANA timezone using timezonefinder before converting local birth time to UTC. Confirm that the selected place is the actual birthplace; geocoding may need a more specific city/state/country name.

## Deploy on Render

Create a Python web service connected to this repository. The included `Procfile` starts Uvicorn. Render will install packages from `requirements.txt`.

## Important limitations

This is an initial calculation-backed release, not a complete Clickastro replacement. It does not yet provide PDF reports, user accounts, saved charts, dasha/bhukti, compatibility scoring or daily transit forecasts. Planetary positions and house cusps depend on accurate birth time, coordinates and timezone. Verify results against a trusted ephemeris before relying on them.

Astrology content is cultural/entertainment information and is not a substitute for professional advice or a guarantee of future events. The current API does not persist submitted birth details as user profiles.

## License

MIT — see [LICENSE](LICENSE).
