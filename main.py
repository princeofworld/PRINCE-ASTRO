from __future__ import annotations

from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo
import json
from urllib.parse import quote
from urllib.request import Request, urlopen
from pathlib import Path
from typing import Any

import swisseph as swe
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from timezonefinder import TimezoneFinder

ROOT = Path(__file__).resolve().parent
SIGNS = ["मेष", "वृषभ", "मिथुन", "कर्क", "सिंह", "कन्या",
         "तुला", "वृश्चिक", "धनु", "मकर", "कुंभ", "मीन"]
NAKSHATRAS = [
    "अश्विनी", "भरणी", "कृत्तिका", "रोहिणी", "मृगशिरा", "आर्द्रा",
    "पुनर्वसु", "पुष्य", "आश्लेषा", "मघा", "पूर्वा फाल्गुनी", "उत्तरा फाल्गुनी",
    "हस्त", "चित्रा", "स्वाती", "विशाखा", "अनुराधा", "ज्येष्ठा",
    "मूल", "पूर्वाषाढ़ा", "उत्तराषाढ़ा", "श्रवण", "धनिष्ठा", "शतभिषा",
    "पूर्वा भाद्रपद", "उत्तरा भाद्रपद", "रेवती"
]
PLANETS = [
    ("सूर्य", swe.SUN), ("चंद्र", swe.MOON), ("मंगल", swe.MARS),
    ("बुध", swe.MERCURY), ("गुरु", swe.JUPITER), ("शुक्र", swe.VENUS),
    ("शनि", swe.SATURN), ("राहु", swe.MEAN_NODE)
]
FLAGS = swe.FLG_SIDEREAL | swe.FLG_SPEED
TZ_FINDER = TimezoneFinder()

app = FastAPI(title="PRINCE ASTRO API", version="0.2.0",
              description="Sidereal birth-chart calculations using Swiss Ephemeris.")

class KundliRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    birth_date: date
    birth_time: time
    place: str = Field(min_length=2, max_length=180)


def norm(degrees: float) -> float:
    return degrees % 360.0


def sign_info(degrees: float) -> dict[str, Any]:
    value = norm(degrees)
    sign_index = int(value // 30)
    within = value % 30
    return {
        "sign": SIGNS[sign_index],
        "sign_index": sign_index,
        "degree": round(within, 4),
        "longitude": round(value, 4),
    }


def nakshatra_info(degrees: float) -> dict[str, Any]:
    span = 360.0 / 27.0
    value = norm(degrees)
    index = min(26, int(value / span))
    pada = min(4, int((value - index * span) / (span / 4)) + 1)
    return {"name": NAKSHATRAS[index], "number": index + 1, "pada": pada}


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "PRINCE ASTRO API"}


@app.post("/api/kundli")
def create_kundli(payload: KundliRequest) -> dict[str, Any]:
    try:
        # Resolve the entered birthplace to coordinates using OpenStreetMap Nominatim.
        query = quote(payload.place.strip())
        request = Request(
            f"https://nominatim.openstreetmap.org/search?q={query}&format=jsonv2&limit=1",
            headers={"User-Agent": "PrinceAstro/1.0 (birth chart location lookup)"}
        )
        with urlopen(request, timeout=12) as response:
            matches = json.loads(response.read().decode("utf-8"))
        if not matches:
            raise ValueError("जन्मस्थान नहीं मिला। कृपया शहर, राज्य और देश लिखें।")
        latitude = float(matches[0]["lat"])
        longitude = float(matches[0]["lon"])
        timezone_name = TZ_FINDER.timezone_at(lat=latitude, lng=longitude)
        if not timezone_name:
            raise ValueError("इस जन्मस्थान का समय-क्षेत्र निर्धारित नहीं हो पाया।")
        local_dt = datetime.combine(payload.birth_date, payload.birth_time).replace(tzinfo=ZoneInfo(timezone_name))
        utc_dt = local_dt.astimezone(timezone.utc)
        hour = utc_dt.hour + utc_dt.minute / 60 + utc_dt.second / 3600
        jd = swe.julday(utc_dt.year, utc_dt.month, utc_dt.day, hour, swe.GREG_CAL)

        swe.set_sid_mode(swe.SIDM_LAHIRI)
        ayanamsha = swe.get_ayanamsa_ut(jd)
        planets: list[dict[str, Any]] = []
        longitudes: dict[str, float] = {}

        for label, planet_id in PLANETS:
            values, returned_flags = swe.calc_ut(jd, planet_id, FLAGS)
            longitude = norm(values[0])
            longitudes[label] = longitude
            item = {
                "name": label,
                **sign_info(longitude),
                "nakshatra": nakshatra_info(longitude),
                "retrograde": values[3] < 0,
            }
            planets.append(item)

        rahu = longitudes["राहु"]
        ketu = norm(rahu + 180.0)
        planets.extend([
            {"name": "केतु", **sign_info(ketu), "nakshatra": nakshatra_info(ketu), "retrograde": True}
        ])

        cusps, angles = swe.houses_ex(jd, latitude, longitude, b"P", swe.FLG_SIDEREAL)
        ascendant = norm(angles[0])
        mc = norm(angles[1])
        sun_moon_gap = norm(longitudes["चंद्र"] - longitudes["सूर्य"])
        tithi_number = int(sun_moon_gap // 12) + 1
        paksha = "शुक्ल पक्ष" if sun_moon_gap < 180 else "कृष्ण पक्ष"
        tithi_names = ["प्रतिपदा", "द्वितीया", "तृतीया", "चतुर्थी", "पंचमी", "षष्ठी",
                       "सप्तमी", "अष्टमी", "नवमी", "दशमी", "एकादशी", "द्वादशी",
                       "त्रयोदशी", "चतुर्दशी", "पूर्णिमा/अमावस्या"]
        tithi_label = tithi_names[min(14, (tithi_number - 1) % 15)]

        return {
            "name": payload.name,
            "system": "निरयन (Lahiri ayanamsha)",
            "birthplace": payload.place,
            "resolved_coordinates": {"latitude": latitude, "longitude": longitude},
            "timezone": timezone_name,
            "utc_datetime": utc_dt.isoformat(),
            "ayanamsha_degrees": round(ayanamsha, 6),
            "ascendant": {**sign_info(ascendant), "nakshatra": nakshatra_info(ascendant)},
            "midheaven": sign_info(mc),
            "moon_sign": sign_info(longitudes["चंद्र"])["sign"],
            "moon_nakshatra": nakshatra_info(longitudes["चंद्र"]),
            "tithi": {"name": tithi_label, "paksha": paksha, "number": tithi_number},
            "planets": planets,
            "house_cusps": [sign_info(float(cusp)) for cusp in cusps],
            "disclaimer": "यह पारंपरिक ज्योतिषीय गणना पर आधारित सांस्कृतिक/मनोरंजन जानकारी है; इसे निश्चित भविष्यवाणी या पेशेवर सलाह न मानें। गणना की सटीकता जन्म समय, स्थान और समय-क्षेत्र की शुद्धता पर निर्भर करती है।"
        }
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Kundli calculation failed: {exc}") from exc


@app.get("/")
def homepage() -> FileResponse:
    return FileResponse(ROOT / "index.html")
