from __future__ import annotations

from datetime import date, datetime, time, timezone, timedelta
import hashlib
import os
import secrets
import hmac
import base64
import uuid
import math
import re
from zoneinfo import ZoneInfo
import json
import time as _time
from threading import Lock
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from pathlib import Path
from typing import Any

import swisseph as swe
from fastapi import FastAPI, HTTPException, Query, Request as FastAPIRequest
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from timezonefinder import TimezoneFinder
from avkahada import naming_syllable
from location_directory import search_location_directory

ROOT = Path(__file__).resolve().parent
SIGNS = ["मेष", "वृषभ", "मिथुन", "कर्क", "सिंह", "कन्या",
         "तुला", "वृश्चिक", "धनु", "मकर", "कुंभ", "मीन"]
TITHI_NAMES = ["प्रतिपदा", "द्वितीया", "तृतीया", "चतुर्थी", "पंचमी", "षष्ठी", "सप्तमी",
               "अष्टमी", "नवमी", "दशमी", "एकादशी", "द्वादशी", "त्रयोदशी", "चतुर्दशी",
               "पूर्णिमा", "अमावस्या"]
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
FLAGS = swe.FLG_SWIEPH | swe.FLG_SIDEREAL | swe.FLG_SPEED

# Canonical, deliberately finite vocabulary for Hindi PDF chart labels.
# Unknown English identifiers must never leak into a Hindi report.
PDF_HINDI_RASHIS = {
    "Aries": "मेष", "Taurus": "वृषभ", "Gemini": "मिथुन",
    "Cancer": "कर्क", "Leo": "सिंह", "Virgo": "कन्या",
    "Libra": "तुला", "Scorpio": "वृश्चिक", "Sagittarius": "धनु",
    "Capricorn": "मकर", "Aquarius": "कुंभ", "Pisces": "मीन",
}
PDF_HINDI_PLANETS = {
    "Sun": "सूर्य", "Moon": "चंद्र", "Mars": "मंगल",
    "Mercury": "बुध", "Jupiter": "गुरु", "Venus": "शुक्र",
    "Saturn": "शनि", "Rahu": "राहु", "Ketu": "केतु",
}
PDF_HINDI_NAKSHATRAS = {
    "Ashwini": "अश्विनी", "Bharani": "भरणी", "Krittika": "कृत्तिका",
    "Rohini": "रोहिणी", "Mrigashira": "मृगशिरा", "Ardra": "आर्द्रा",
    "Punarvasu": "पुनर्वसु", "Pushya": "पुष्य", "Ashlesha": "आश्लेषा",
    "Magha": "मघा", "Purva Phalguni": "पूर्वा फाल्गुनी",
    "Uttara Phalguni": "उत्तरा फाल्गुनी", "Hasta": "हस्त",
    "Chitra": "चित्रा", "Swati": "स्वाती", "Vishakha": "विशाखा",
    "Anuradha": "अनुराधा", "Jyeshtha": "ज्येष्ठा", "Mula": "मूल",
    "Purva Ashadha": "पूर्वाषाढ़ा", "Uttara Ashadha": "उत्तराषाढ़ा",
    "Shravana": "श्रवण", "Dhanishta": "धनिष्ठा", "Shatabhisha": "शतभिषा",
    "Purva Bhadrapada": "पूर्वा भाद्रपद",
    "Uttara Bhadrapada": "उत्तरा भाद्रपद", "Revati": "रेवती",
}
PDF_HINDI_PAYA = {
    "Gold": "स्वर्ण", "Silver": "रजत", "Copper": "ताम्र", "Iron": "लौह",
}
PDF_HINDI_HEADERS = {
    "Planet": "ग्रह", "Sign": "राशि", "Degree": "अंश",
    "House": "भाव", "Nakshatra": "नक्षत्र", "Pada": "चरण",
    "Retrograde": "वक्री", "Ascendant": "लग्न", "D1": "जन्म कुण्डली",
    "D9": "नवांश कुण्डली", "Position": "स्थिति", "Result": "फल",
}
PDF_HINDI_TERMS = {
    **PDF_HINDI_RASHIS, **PDF_HINDI_PLANETS,
    **PDF_HINDI_NAKSHATRAS, **PDF_HINDI_PAYA, **PDF_HINDI_HEADERS,
}
PDF_HINDI_ALLOWED = frozenset(
    list(SIGNS) + [name for name, _ in PLANETS] + ["केतु"] + NAKSHATRAS
    + list(PDF_HINDI_PAYA.values()) + list(PDF_HINDI_HEADERS.values())
)


def strict_hindi_pdf_term(value: str) -> str:
    """Translate only explicitly mapped PDF vocabulary; reject unknown English."""
    raw = str(value or "").strip()
    if raw in PDF_HINDI_ALLOWED:
        return raw
    translated = PDF_HINDI_TERMS.get(raw)
    if translated is None:
        raise ValueError(f"Hindi PDF term is not mapped: {raw!r}")
    return translated


TZ_FINDER = TimezoneFinder()


def resolve_timezone(latitude: float, longitude: float) -> str | None:
    """Resolve IANA timezone from validated geographic coordinates."""
    return TZ_FINDER.timezone_at(lat=latitude, lng=longitude)


def resolve_birth_datetime(birth_date: date, birth_time: time,
                           timezone_name: str) -> tuple[datetime, bool]:
    """Resolve a local wall time safely; reject DST gaps and flag DST folds."""
    if birth_time.tzinfo is not None:
        raise ValueError("जन्म समय स्थानीय समय होना चाहिए; UTC offset न जोड़ें।")
    zone = ZoneInfo(timezone_name)
    naive = datetime.combine(birth_date, birth_time)
    candidates: list[datetime] = []
    for fold in (0, 1):
        candidate = naive.replace(tzinfo=zone, fold=fold)
        round_trip = candidate.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)
        if round_trip == naive and all(
            candidate.utcoffset() != existing.utcoffset() for existing in candidates
        ):
            candidates.append(candidate)
    if not candidates:
        raise ValueError(
            "यह स्थानीय समय DST परिवर्तन के कारण मौजूद नहीं है। कृपया जन्म समय जाँचें।"
        )
    # For the rare repeated clock hour, choose the first occurrence consistently.
    return candidates[0], len(candidates) > 1


def ephemeris_source(returned_flags: int) -> str:
    """Identify the actual Swiss Ephemeris calculation backend returned by calc_ut."""
    if returned_flags & swe.FLG_JPLEPH:
        return "JPL"
    if returned_flags & swe.FLG_SWIEPH:
        return "Swiss Ephemeris"
    if returned_flags & swe.FLG_MOSEPH:
        return "Swiss Ephemeris · Moshier model"
    return "Unknown"


def calculate_planet_positions(julian_day_ut: float) -> tuple[list[dict[str, Any]], dict[str, float], dict[str, str]]:
    """Calculate Lahiri sidereal positions and retain the backend actually used."""
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    planets: list[dict[str, Any]] = []
    longitudes: dict[str, float] = {}
    sources: dict[str, str] = {}
    for label, planet_id in PLANETS:
        values, returned_flags = swe.calc_ut(julian_day_ut, planet_id, FLAGS)
        longitude = norm(values[0])
        if not math.isfinite(longitude) or not math.isfinite(values[3]):
            raise ValueError(f"{label} की ग्रह-स्थिति की गणना मान्य नहीं है।")
        longitudes[label] = longitude
        sources[label] = ephemeris_source(returned_flags)
        planets.append({
            "name": label,
            **sign_info(longitude),
            "nakshatra": nakshatra_info(longitude),
            "retrograde": values[3] < 0,
            "speed_longitude_deg_per_day": round(values[3], 8),
            "ephemeris_source": sources[label],
        })
    rahu = next(p for p in planets if p["name"] == "राहु")
    ketu_longitude = norm(longitudes["राहु"] + 180.0)
    planets.append({
        "name": "केतु",
        **sign_info(ketu_longitude),
        "nakshatra": nakshatra_info(ketu_longitude),
        "retrograde": rahu["retrograde"],
        "speed_longitude_deg_per_day": rahu["speed_longitude_deg_per_day"],
        "ephemeris_source": "राहु के mean node का 180° antipode",
    })
    return planets, longitudes, sources


def calculate_tithi(sun_longitude: float, moon_longitude: float) -> dict[str, Any]:
    """Return an unambiguous tithi name and paksha from the Sun-Moon elongation."""
    elongation = norm(moon_longitude - sun_longitude)
    lunar_day_number = min(30, int(elongation // 12.0) + 1)
    paksha = "शुक्ल पक्ष" if lunar_day_number <= 15 else "कृष्ण पक्ष"
    paksha_tithi_number = ((lunar_day_number - 1) % 15) + 1
    if paksha_tithi_number == 15:
        name = "पूर्णिमा" if paksha == "शुक्ल पक्ष" else "अमावस्या"
    else:
        name = TITHI_NAMES[paksha_tithi_number - 1]
    return {
        "name": name, "paksha": paksha, "number": paksha_tithi_number,
        "lunar_day_number": lunar_day_number,
        "elongation_degrees": round(elongation, 8),
    }


def request_cache_key(*parts: Any) -> str:
    """Create a unique, input-bound cache token for every calculation request."""
    payload = json.dumps(
        {"inputs": [str(part or "").strip().casefold() for part in parts],
         "nonce": uuid.uuid4().hex},
        ensure_ascii=False, separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def degree_components(degrees: float) -> dict[str, Any]:
    """Return a stable D° M′ S″ breakdown without changing the legacy decimal degree."""
    value = norm(degrees) % 30.0
    whole = int(value)
    minute_value = (value - whole) * 60.0
    minutes = int(minute_value)
    seconds = round((minute_value - minutes) * 60.0, 2)
    if seconds >= 60:
        seconds = 0.0
        minutes += 1
    if minutes >= 60:
        minutes = 0
        whole = (whole + 1) % 30
    return {"degrees": whole, "minutes": minutes, "seconds": seconds,
            "text": f"{whole}° {minutes:02d}′ {seconds:05.2f}″"}


def calculate_ascendant_geometric_check(julian_day_ut: float, latitude: float,
                                        longitude: float, ayanamsha: float) -> float:
    """Independent spherical-horizon/ecliptic intersection check of the sidereal ascendant."""
    ecliptic = swe.calc_ut(julian_day_ut, swe.ECL_NUT, swe.FLG_SWIEPH)[0]
    mean_obliquity = math.radians(ecliptic[0])
    # pyswisseph sidtime() already returns Greenwich apparent sidereal time.
    local_sidereal_degrees = (swe.sidtime(julian_day_ut) * 15.0 + longitude) % 360.0
    theta = math.radians(local_sidereal_degrees)
    phi = math.radians(latitude)
    a = math.cos(phi) * math.cos(theta)
    b = (math.cos(phi) * math.sin(theta) * math.cos(mean_obliquity)
         + math.sin(phi) * math.sin(mean_obliquity))
    tropical_ascendant = math.degrees(math.atan2(a, -b)) % 360.0
    return norm(tropical_ascendant - ayanamsha)


def navamsa_sign_index(longitude: float) -> int:
    """Return the D9 sign index using nine equal 3°20′ divisions per D1 sign."""
    value = norm(longitude)
    sign_index = int(value // 30.0)
    navamsa_part = min(8, int((value % 30.0) / (30.0 / 9.0)))
    return (sign_index * 9 + navamsa_part) % 12


def navamsa_degree(longitude: float) -> float:
    """Degree within the D9 sign, from 0° to just under 30°."""
    within_sign = norm(longitude) % 30.0
    return ((within_sign % (30.0 / 9.0)) * 9.0)


def build_navamsa_chart(planets: list[dict[str, Any]],
                        ascendant_longitude: float) -> dict[str, Any]:
    """Build a whole-sign D9 chart without altering the D1 placements."""
    lagna_index = navamsa_sign_index(ascendant_longitude)
    d9_planets = []
    for planet in planets:
        d9_sign = navamsa_sign_index(planet["longitude"])
        d9_degree = navamsa_degree(planet["longitude"])
        d9_planets.append({
            "name": planet["name"],
            "sign": SIGNS[d9_sign],
            "sign_index": d9_sign,
            "degree": round(d9_degree, 6),
            "degree_dms": degree_components(d9_degree),
            "house": ((d9_sign - lagna_index) % 12) + 1,
            "retrograde": planet.get("retrograde", False),
        })
    houses = [
        {"house": house, "sign": SIGNS[(lagna_index + house - 1) % 12],
         "planets": [p["name"] for p in d9_planets if p["house"] == house]}
        for house in range(1, 13)
    ]
    d9_by_name = {p["name"]: p for p in d9_planets}
    rahu_house = d9_by_name["राहु"]["house"]
    ketu_house = d9_by_name["केतु"]["house"]
    node_house_separation = (ketu_house - rahu_house) % 12
    if node_house_separation != 6:
        raise ValueError("D9 में राहु-केतु अक्ष 7 भाव दूर होना चाहिए।")
    return {
        "chart": "D9 Navamsa",
        "house_method": "Whole-sign houses from Navamsa Lagna",
        "ascendant": {"sign": SIGNS[lagna_index], "sign_index": lagna_index,
                      "house": 1,
                      "degree": round(navamsa_degree(ascendant_longitude), 6),
                      "degree_dms": degree_components(navamsa_degree(ascendant_longitude))},
        "moon_sign": d9_by_name["चंद्र"]["sign"],
        "moon_house": d9_by_name["चंद्र"]["house"],
        "rahu_ketu_axis": {"rahu_house": rahu_house, "ketu_house": ketu_house,
                           "separation_houses": node_house_separation + 1,
                           "opposite": True},
        "verified": True,
        "mars": next(p for p in d9_planets if p["name"] == "मंगल"),
        "venus": next(p for p in d9_planets if p["name"] == "शुक्र"),
        "jupiter": next(p for p in d9_planets if p["name"] == "गुरु"),
        "planets": d9_planets,
        "houses": houses,
        "seventh_house": houses[6],
    }

app = FastAPI(title="PRINCE ASTRO API", version="0.3.0",
              description="Sidereal birth-chart calculations using Swiss Ephemeris.")


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


# India-only Profile OTP authentication via MSG91. MSG91 manages OTP generation and expiry.
class ProfileOtpSendRequest(BaseModel):
    phone: str = Field(min_length=10, max_length=24)

class ProfileOtpVerifyRequest(BaseModel):
    phone: str = Field(min_length=10, max_length=24)
    otp: str = Field(min_length=4, max_length=9, pattern=r"^[0-9]{4,9}$")

_PROFILE_OTP_EVENTS: dict[str, list[float]] = {}
_PROFILE_OTP_PENDING: dict[str, float] = {}
_PROFILE_OTP_LOCK = Lock()

def _normalize_indian_mobile(value: str) -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) == 10:
        national = digits
    elif len(digits) == 12 and digits.startswith("91"):
        national = digits[2:]
    else:
        raise HTTPException(status_code=422, detail="केवल भारत का 10 अंकों वाला मोबाइल नंबर या +91 नंबर दर्ज करें।")
    if not re.fullmatch(r"[6-9][0-9]{9}", national):
        raise HTTPException(status_code=422, detail="मान्य भारतीय मोबाइल नंबर दर्ज करें।")
    return "91" + national

def _profile_session_secret() -> str:
    secret = os.getenv("PROFILE_SESSION_SECRET", "").strip()
    if len(secret) < 32:
        raise HTTPException(status_code=503, detail="Profile login configure नहीं है। Render में कम-से-कम 32 अक्षरों का PROFILE_SESSION_SECRET जोड़ें।")
    return secret

def _profile_otp_config() -> tuple[str, str, str]:
    authkey = os.getenv("MSG91_AUTHKEY", "").strip()
    template_id = os.getenv("MSG91_OTP_TEMPLATE_ID", "").strip()
    secret = _profile_session_secret()
    if not authkey or not template_id:
        raise HTTPException(status_code=503, detail="SMS OTP सेवा configure नहीं है।")
    return authkey, template_id, secret

def _profile_rate_limit(key: str, limit: int, window_seconds: int) -> bool:
    now = _time.time()
    with _PROFILE_OTP_LOCK:
        events = [stamp for stamp in _PROFILE_OTP_EVENTS.get(key, []) if now - stamp < window_seconds]
        if len(events) >= limit:
            _PROFILE_OTP_EVENTS[key] = events
            return False
        events.append(now)
        _PROFILE_OTP_EVENTS[key] = events
        return True

def _msg91_send_otp(phone: str, authkey: str, template_id: str) -> bool:
    query = urlencode({"template_id": template_id, "mobile": phone, "otp_length": 6, "otp_expiry": 5})
    req = Request("https://control.msg91.com/api/v5/otp?" + query, data=b"{}",
                  headers={"authkey": authkey, "Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(req, timeout=12) as response:
            data = json.loads(response.read().decode("utf-8"))
        return isinstance(data, dict) and data.get("type") == "success" and bool(data.get("request_id"))
    except Exception:
        return False

def _msg91_verify_otp(phone: str, otp: str, authkey: str) -> bool:
    query = urlencode({"otp": otp, "mobile": phone})
    req = Request("https://control.msg91.com/api/v5/otp/verify?" + query,
                  headers={"authkey": authkey}, method="GET")
    try:
        with urlopen(req, timeout=12) as response:
            data = json.loads(response.read().decode("utf-8"))
        return isinstance(data, dict) and data.get("type") == "success"
    except Exception:
        return False

def _issue_profile_session(identity: str, secret: str) -> str:
    expires = int(_time.time()) + 900
    subject = base64.urlsafe_b64encode(identity.encode("utf-8")).decode("ascii").rstrip("=")
    payload = f"{subject}.{expires}.{secrets.token_urlsafe(12)}"
    encoded = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii").rstrip("=")
    signature = hmac.new(secret.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).hexdigest()
    return encoded + "." + signature

def _verify_profile_session(token: str, secret: str) -> str | None:
    try:
        encoded, supplied_signature = token.split(".", 1)
        expected = hmac.new(secret.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(supplied_signature, expected):
            return None
        padded = encoded + "=" * (-len(encoded) % 4)
        subject, expires, _nonce = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8").split(".", 2)
        if int(expires) < int(_time.time()):
            return None
        subject += "=" * (-len(subject) % 4)
        identity = base64.urlsafe_b64decode(subject.encode("ascii")).decode("utf-8")
        valid_phone = bool(re.fullmatch(r"91[6-9][0-9]{9}", identity))
        valid_google = bool(re.fullmatch(r"google:[^\s@]+@[^\s@]+", identity))
        return identity if (valid_phone or valid_google) else None
    except Exception:
        return None

class GoogleProfileLoginRequest(BaseModel):
    code: str = Field(min_length=10, max_length=4096)

@app.get("/api/profile/google/config")
def profile_google_config() -> dict[str, str]:
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    if not client_id:
        raise HTTPException(status_code=503, detail="Google login अभी configure नहीं है।")
    return {"client_id": client_id}

@app.post("/api/profile/google/login")
def profile_google_login(payload: GoogleProfileLoginRequest) -> dict[str, Any]:
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    secret = _profile_session_secret()
    if not client_id or not client_secret:
        raise HTTPException(status_code=503, detail="Google OAuth Client ID और Client Secret Render में configure करें।")
    # Google Identity Services popup authorization-code model uses postmessage.
    form = urlencode({"code": payload.code, "client_id": client_id,
                      "client_secret": client_secret, "redirect_uri": "postmessage",
                      "grant_type": "authorization_code"}).encode("utf-8")
    req = Request("https://oauth2.googleapis.com/token", data=form,
                  headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
                  method="POST")
    try:
        with urlopen(req, timeout=12) as response:
            tokens = json.loads(response.read().decode("utf-8"))
        id_token = str(tokens.get("id_token", ""))
        if not id_token:
            raise ValueError("Google did not return an ID token")
        query = urlencode({"id_token": id_token})
        verify_req = Request("https://oauth2.googleapis.com/tokeninfo?" + query,
                             headers={"Accept": "application/json"})
        with urlopen(verify_req, timeout=10) as response:
            claims = json.loads(response.read().decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=401, detail="Google authorization code verify नहीं हुआ। दोबारा login करें।")
    if claims.get("aud") != client_id or claims.get("iss") not in {"accounts.google.com", "https://accounts.google.com"}:
        raise HTTPException(status_code=401, detail="Google credential इस वेबसाइट के लिए मान्य नहीं है।")
    if claims.get("email_verified") not in {"true", True}:
        raise HTTPException(status_code=401, detail="Google account का verified email आवश्यक है।")
    email = str(claims.get("email", "")).strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+", email):
        raise HTTPException(status_code=401, detail="Google account email मान्य नहीं है।")
    return {"status": "verified", "email": email, "name": str(claims.get("name", ""))[:120],
            "session_token": _issue_profile_session("google:" + email, secret), "expires_in": 900}


@app.post("/api/profile/otp/send")
def send_profile_otp(payload: ProfileOtpSendRequest, request: FastAPIRequest) -> dict[str, Any]:
    authkey, template_id, _secret = _profile_otp_config()
    phone = _normalize_indian_mobile(payload.phone)
    client_ip = request.client.host if request.client else "unknown"
    if not _profile_rate_limit("send-phone:" + phone, 3, 900):
        raise HTTPException(status_code=429, detail="इस नंबर पर OTP भेजने की सीमा पूरी हुई। 15 मिनट बाद प्रयास करें।")
    if not _profile_rate_limit("send-ip:" + client_ip, 8, 900):
        raise HTTPException(status_code=429, detail="बहुत अधिक OTP अनुरोध हुए। कुछ देर बाद प्रयास करें।")
    if not _msg91_send_otp(phone, authkey, template_id):
        raise HTTPException(status_code=502, detail="MSG91 से OTP भेजने की पुष्टि नहीं मिली। नंबर और MSG91 OTP template/DLT configuration जाँचें।")
    with _PROFILE_OTP_LOCK:
        _PROFILE_OTP_PENDING[phone] = _time.time()
    return {"status": "sent", "message": "OTP भेजने का अनुरोध सफल हुआ। OTP 5 मिनट तक मान्य है।"}

@app.post("/api/profile/otp/verify")
def verify_profile_otp(payload: ProfileOtpVerifyRequest) -> dict[str, Any]:
    authkey, _template_id, secret = _profile_otp_config()
    phone = _normalize_indian_mobile(payload.phone)
    with _PROFILE_OTP_LOCK:
        sent_at = _PROFILE_OTP_PENDING.get(phone)
    if sent_at is None or _time.time() - sent_at > 300:
        raise HTTPException(status_code=400, detail="OTP की समय-सीमा समाप्त है। नया OTP भेजें।")
    if not _profile_rate_limit("verify-phone:" + phone, 5, 600):
        raise HTTPException(status_code=429, detail="कई गलत प्रयास हुए। नया OTP बाद में भेजें।")
    if not _msg91_verify_otp(phone, payload.otp, authkey):
        raise HTTPException(status_code=400, detail="OTP गलत या expire हो चुका है। दोबारा जाँचें।")
    with _PROFILE_OTP_LOCK:
        _PROFILE_OTP_PENDING.pop(phone, None)
    return {"status": "verified", "session_token": _issue_profile_session(phone, secret), "expires_in": 900}


class KundliRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    request_id: str | None = Field(default=None, max_length=100)
    birth_date: date
    birth_time: time
    place: str = Field(min_length=2, max_length=180)
    gender: str | None = Field(default=None, max_length=20)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


MANGlik_CONSIDERED_HOUSES = frozenset({1, 2, 4, 7, 8, 12})


def _manglik_house_placements(mars_sign_index: int,
                              reference_signs: dict[str, int]) -> dict[str, int]:
    """One house-placement implementation shared by D1 and D9 Manglik checks."""
    return {
        label: ((mars_sign_index - reference_sign_index) % 12) + 1
        for label, reference_sign_index in reference_signs.items()
    }


def _manglik_house_flags(placements: dict[str, int]) -> dict[str, bool]:
    """Return per-reference Manglik flags using the single canonical house set."""
    return {
        label: house in MANGlik_CONSIDERED_HOUSES
        for label, house in placements.items()
    }


def manglik_assessment(planets: list[dict[str, Any]], asc_sign_index: int) -> dict[str, Any]:
    """Report Mars houses from each reference, naming Mars as the placed planet."""
    mars = next(p for p in planets if p["name"] == "मंगल")
    mars_sign = mars["sign_index"]
    references = {
        "मंगल, लग्न से / Mars from Ascendant": asc_sign_index,
        "मंगल, चंद्र से / Mars from Moon": next(p["sign_index"] for p in planets if p["name"] == "चंद्र"),
        "मंगल, शुक्र से / Mars from Venus": next(p["sign_index"] for p in planets if p["name"] == "शुक्र"),
    }
    placements = _manglik_house_placements(mars_sign, references)
    flags = _manglik_house_flags(placements)
    return {
        "mars_house_from_lagna": placements["मंगल, लग्न से / Mars from Ascendant"],
        "placements": placements,
        "flags": flags,
        "traditional_indicator": any(flags.values()),
        "method_note": "मंगल के 1, 2, 4, 7, 8 या 12वें भाव में होने की पारंपरिक जाँच; लग्न, चंद्र और शुक्र से अलग-अलग मत प्रचलित हैं। यह सरलीकृत संकेत है, अंतिम दोष-निर्णय नहीं।"
    }


def _angle_distance(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


def _within_node_axis(planet_longitudes: list[float], rahu: float, ketu: float) -> bool:
    """Check whether all seven classical planets lie on either single Rahu-Ketu arc."""
    def forward_distance(start: float, end: float) -> float:
        return (end - start) % 360.0
    span = forward_distance(rahu, ketu)
    distances = [forward_distance(rahu, value) for value in planet_longitudes]
    return all(value <= span for value in distances) or all(value >= span for value in distances)


def build_kundli_dosha_assessment(manglik: dict[str, Any], planets: list[dict[str, Any]],
                                  asc_sign_index: int,
                                  navamsa: dict[str, Any] | None = None) -> dict[str, Any]:
    """Screen selected widely-used traditional indicators; never present this as exhaustive."""
    items = []
    detected_keys: set[str] = set()
    emitted_keys: set[str] = set()
    by_name = {p["name"]: p for p in planets}
    d9_planet_names = {"सूर्य", "चंद्र", "मंगल", "बुध", "गुरु", "शुक्र", "शनि", "राहु", "केतु"}
    supplied_d9_planets = (navamsa or {}).get("planets", []) if isinstance(navamsa, dict) else []
    d9_axis = navamsa.get("rahu_ketu_axis", {}) if isinstance(navamsa, dict) else {}
    d9_is_complete = bool(
        isinstance(navamsa, dict)
        and navamsa.get("verified") is True
        and isinstance(navamsa.get("ascendant"), dict)
        and isinstance(navamsa["ascendant"].get("sign_index"), int)
        and 0 <= navamsa["ascendant"]["sign_index"] <= 11
        and isinstance(supplied_d9_planets, list)
        and len(supplied_d9_planets) == 9
        and {p.get("name") for p in supplied_d9_planets if isinstance(p, dict)} == d9_planet_names
        and all(
            isinstance(p, dict) and isinstance(p.get("sign_index"), int)
            and 0 <= p["sign_index"] <= 11 and isinstance(p.get("house"), int)
            and 1 <= p["house"] <= 12
            for p in supplied_d9_planets
        )
        and all(
            p["house"] == ((p["sign_index"] - navamsa["ascendant"]["sign_index"]) % 12) + 1
            for p in supplied_d9_planets
        )
        and isinstance(navamsa.get("houses"), list)
        and len(navamsa["houses"]) == 12
        and all(isinstance(h, dict) and h.get("house") == index + 1
                for index, h in enumerate(navamsa["houses"]))
        and isinstance(d9_axis, dict)
        and isinstance(d9_axis.get("rahu_house"), int)
        and isinstance(d9_axis.get("ketu_house"), int)
        and d9_axis.get("opposite") is True
        and d9_axis.get("separation_houses") == 7
        and (d9_axis["ketu_house"] - d9_axis["rahu_house"]) % 12 == 6
        and d9_axis["rahu_house"] == next(p["house"] for p in supplied_d9_planets if p["name"] == "राहु")
        and d9_axis["ketu_house"] == next(p["house"] for p in supplied_d9_planets if p["name"] == "केतु")
    )
    d9_planets = {p["name"]: p for p in supplied_d9_planets if isinstance(p, dict)} if d9_is_complete else {}
    d9_mars = d9_planets.get("मंगल")
    d9_moon = d9_planets.get("चंद्र")
    d9_venus = d9_planets.get("शुक्र")
    d9_manglik_placements = {}
    if d9_mars and d9_moon and d9_venus:
        d9_lagna = navamsa["ascendant"]["sign_index"]
        d9_manglik_placements = _manglik_house_placements(
            d9_mars["sign_index"],
            {
                "मंगल, नवांश लग्न से / Mars from D9 Ascendant": d9_lagna,
                "मंगल, D9 चंद्र से / Mars from D9 Moon": d9_moon["sign_index"],
                "मंगल, D9 शुक्र से / Mars from D9 Venus": d9_venus["sign_index"],
            },
        )
    d9_manglik_flags = _manglik_house_flags(d9_manglik_placements)
    d9_manglik = any(d9_manglik_flags.values())
    mars_sign = by_name["मंगल"]["sign_index"]
    jupiter_sign = by_name["गुरु"]["sign_index"]
    jupiter_to_mars_house = ((mars_sign - jupiter_sign) % 12) + 1
    jupiter_influences_mars = jupiter_to_mars_house in {1, 5, 7, 9}
    mars_natural_strength = mars_sign in {0, 7, 9}  # own signs Aries/Scorpio; exaltation Capricorn
    manglik_cancellation_candidates = []
    if mars_natural_strength:
        manglik_cancellation_candidates.append(
            "D1 में मंगल अपनी राशि (मेष/वृश्चिक) या उच्च राशि (मकर) में है"
        )
    if jupiter_influences_mars:
        manglik_cancellation_candidates.append(
            "D1 में गुरु की युति/पाराशरी दृष्टि मंगल पर है"
        )
    if d9_mars and d9_planets.get("गुरु"):
        d9_jupiter = d9_planets["गुरु"]
        d9_mars_sign = d9_mars["sign_index"]
        d9_jupiter_to_mars = ((d9_mars_sign - d9_jupiter["sign_index"]) % 12) + 1
        if d9_mars_sign in {0, 7, 9}:
            manglik_cancellation_candidates.append(
                "D9 में मंगल अपनी राशि (मेष/वृश्चिक) या उच्च राशि (मकर) में है"
            )
        if d9_jupiter_to_mars in {1, 5, 7, 9}:
            manglik_cancellation_candidates.append(
                "D9 में गुरु की युति/पाराशरी दृष्टि मंगल पर है"
            )
    def add(name: str, reason: str, key: str, status: str = "संभावित पारंपरिक संकेत मिला") -> None:
        if key in emitted_keys:
            return
        emitted_keys.add(key)
        if status == "संभावित पारंपरिक संकेत मिला":
            detected_keys.add(key)
        items.append({"name": name, "status": status, "reason": reason,
                      "remedy": "नीचे दिए गए उपाय वैकल्पिक पारंपरिक/आस्थात्मक सुझाव हैं।",
                      "remedy_levels": remedy_levels_for(key)})

    if manglik["traditional_indicator"]:
        placements = ", ".join(
            f"{label}: {house}वाँ भाव" for label, house in manglik["placements"].items()
            if house in {1, 2, 4, 7, 8, 12}
        )
        d9_summary = (
            " D9 में मंगल भाव: " + ", ".join(
                f"{label}: {house}वाँ" for label, house in d9_manglik_placements.items()
            ) + ("; D9 में भी सूचीबद्ध भाव-संकेत है।" if d9_manglik else "; D9 में सूचीबद्ध भाव-संकेत दोहराया नहीं गया।")
            if d9_manglik_placements else ""
        )
        candidate_summary = (
            " संभावित शमन-संकेत: " + "; ".join(manglik_cancellation_candidates) + "."
            if manglik_cancellation_candidates else
            " चुने गए सरल शमन-संकेत नहीं मिले; इससे अन्य परंपरागत अपवाद सिद्ध/निरस्त नहीं होते."
        )
        add("मंगल दोष", placements + "." + d9_summary + candidate_summary, "manglik")
    else:
        d9_note = (
            " D9 में मंगल के सूचीबद्ध भाव: " + ", ".join(
                f"{label}: {house}वाँ" for label, house in d9_manglik_placements.items()
            ) + ("; D9 में अलग संकेत मिला।" if d9_manglik else "; D9 में भी सूचीबद्ध भाव-संकेत नहीं मिला।")
            if d9_manglik_placements else ""
        )
        add("मंगल दोष की प्रारंभिक जाँच",
            "D1 लग्न, चंद्र और शुक्र से सूचीबद्ध भावों में संकेत नहीं मिला।" + d9_note,
            "manglik", "इस सरल D1 जाँच में संकेत नहीं मिला")

    rahu, ketu = by_name["राहु"]["longitude"], by_name["केतु"]["longitude"]
    classical = ["सूर्य", "चंद्र", "मंगल", "बुध", "गुरु", "शुक्र", "शनि"]
    classical_longitudes = [by_name[n]["longitude"] for n in classical]
    if _within_node_axis(classical_longitudes, rahu, ketu):
        add("कालसर्प योग/दोष का संभावित संकेत",
            "सात पारंपरिक ग्रह राहु-केतु के एक ही अर्ध-चाप में आते हैं। पूर्ण नियम और अपवाद परंपरा के अनुसार बदलते हैं।",
            "kaalsarpa")
    else:
        items.append({"name":"कालसर्प योग/दोष", "status":"इस गणितीय जाँच में संकेत नहीं मिला",
                      "reason":"सात पारंपरिक ग्रह राहु-केतु के एक ही अर्ध-चाप में नहीं हैं।",
                      "remedy":"कोई विशेष उपाय आवश्यक नहीं बताया जा रहा।"})

    for luminary in ("सूर्य", "चंद्र"):
        for node in ("राहु", "केतु"):
            gap = _angle_distance(by_name[luminary]["longitude"], by_name[node]["longitude"])
            if gap <= 12:
                add("ग्रहण योग का संभावित संकेत",
                    f"{luminary} और {node} के बीच लगभग {gap:.1f}° का अंतर है; प्रयुक्त सीमा 12° है।",
                    "grahan")
                break

    for title, first, second, key in [
        ("गुरु-चांडाल योग", "गुरु", "राहु", "guru_chandal"),
        ("गुरु-केतु युति का संकेत", "गुरु", "केतु", "guru_ketu"),
        ("श्रापित योग", "शनि", "राहु", "shrapit"),
        ("अंगारक योग", "मंगल", "राहु", "angarak"),
        ("मंगल-केतु युति का संकेत", "मंगल", "केतु", "angarak"),
        ("शनि-केतु युति का संकेत", "शनि", "केतु", "shrapit"),
    ]:
        gap = _angle_distance(by_name[first]["longitude"], by_name[second]["longitude"])
        if gap <= 8:
            add(title, f"{first} और {second} के बीच लगभग {gap:.1f}° की युति (सरल 8° सीमा)।", key)

    moon_saturn_gap = _angle_distance(by_name["चंद्र"]["longitude"], by_name["शनि"]["longitude"])
    moon_saturn_same_sign = by_name["चंद्र"]["sign_index"] == by_name["शनि"]["sign_index"]
    if moon_saturn_same_sign and moon_saturn_gap <= 8:
        add("विष योग का संभावित संकेत",
            f"चंद्रमा और शनि के बीच लगभग {moon_saturn_gap:.1f}° की युति (सरल 8° सीमा)।",
            "vish")

    # Pitru-related combinations are indicators only; traditions do not share
    # one universally accepted mathematical definition.
    ninth_sign_index = (asc_sign_index + 8) % 12
    ninth_lord = _SIGN_LORD[ninth_sign_index]
    pitru_indicators = []
    for node in ("राहु", "केतु"):
        if by_name[node]["house"] == 9:
            pitru_indicators.append(f"{node} नवम भाव में")
        sun_gap = _angle_distance(by_name["सूर्य"]["longitude"], by_name[node]["longitude"])
        if sun_gap <= 12:
            pitru_indicators.append(f"सूर्य-{node} लगभग {sun_gap:.1f}°")
        lord_gap = _angle_distance(by_name[ninth_lord]["longitude"], by_name[node]["longitude"])
        if lord_gap <= 8:
            pitru_indicators.append(f"नवमेश {ninth_lord}-{node} लगभग {lord_gap:.1f}°")
    ninth_lord_saturn_gap = _angle_distance(
        by_name[ninth_lord]["longitude"], by_name["शनि"]["longitude"]
    )
    if ninth_lord_saturn_gap <= 8:
        pitru_indicators.append(f"नवमेश {ninth_lord}-शनि लगभग {ninth_lord_saturn_gap:.1f}°")
    if pitru_indicators:
        items.append({
            "name": "पितृ-संबंधी पारंपरिक संकेत (निश्चित दोष नहीं)",
            "status": "समीक्षा योग्य संकेत",
            "reason": "; ".join(pitru_indicators),
            "remedy": "केवल इन संकेतों से पितृ दोष का अंतिम निर्णय नहीं किया जा सकता।",
            "remedy_levels": remedy_levels_for("daily"),
        })

    moon_house = by_name["चंद्र"]["house"]
    excluded = {"सूर्य", "चंद्र", "राहु", "केतु"}
    adjacent_houses = {(moon_house % 12) + 1, ((moon_house - 2) % 12) + 1}
    occupied_adjacent = [p["name"] for p in planets
                         if p["name"] not in excluded and p["house"] in adjacent_houses]
    kendras_from_moon = {moon_house, ((moon_house + 2) % 12) + 1,
                         ((moon_house + 5) % 12) + 1, ((moon_house + 8) % 12) + 1}
    occupied_kendras = [p["name"] for p in planets
                        if p["name"] not in excluded and p["house"] in kendras_from_moon]
    lagna_kendras = {1, 4, 7, 10}
    moon_in_lagna_kendra = moon_house in lagna_kendras
    planets_in_lagna_kendras = [
        p["name"] for p in planets
        if p["name"] not in excluded and p["house"] in lagna_kendras
    ]
    kemadruma_cancellations = []
    if moon_in_lagna_kendra:
        kemadruma_cancellations.append("चंद्र लग्न से केंद्र में है")
    if planets_in_lagna_kendras:
        kemadruma_cancellations.append("लग्न से केंद्र में ग्रह: " + ", ".join(planets_in_lagna_kendras))
    if occupied_adjacent:
        kemadruma_cancellations.append("चंद्र से 2/12 में ग्रह: " + ", ".join(occupied_adjacent))
    if occupied_kendras:
        kemadruma_cancellations.append("चंद्र से केंद्र में ग्रह: " + ", ".join(occupied_kendras))
    if not kemadruma_cancellations:
        add("केमद्रुम योग का संभावित संकेत",
            "चंद्र से 2/12 में ग्रह नहीं, चंद्र से केंद्र में ग्रह नहीं और चंद्र लग्न से केंद्र में नहीं है; यह प्रारंभिक D1 जाँच है।",
            "kemadruma")
    else:
        items.append({
            "name": "केमद्रुम दोष-भंग की प्रारंभिक जाँच",
            "status": "संभावित अपवाद/शमन संकेत",
            "reason": "; ".join(kemadruma_cancellations),
            "remedy": "ये चुने हुए पारंपरिक अपवाद हैं; पूरी कुंडली के बिना अंतिम निर्णय नहीं।",
            "remedy_levels": remedy_levels_for("kemadruma"),
        })

    return {
        "checked": [("मंगल (D1/D9 और चुने हुए शमन-संकेत)" if d9_is_complete else "मंगल (D1 और चुने हुए शमन-संकेत)"), "कालसर्प (राहु-केतु अक्ष)",
                    "ग्रहण (सूर्य/चंद्र-राहु/केतु)", "गुरु-चांडाल", "गुरु-केतु युति",
                    "श्रापित (शनि-राहु/केतु)", "अंगारक (मंगल-राहु/केतु)",
                    "विष योग (चंद्र-शनि)", "पितृ-संबंधी संकेत (परंपरा-निर्भर)",
                    "केमद्रुम और चुने हुए अपवाद"],
        "items": items,
        "not_found": [label for key, label in {
            "kaalsarpa": "कालसर्प योग/दोष", "grahan": "ग्रहण योग",
            "guru_chandal": "गुरु-चांडाल योग", "guru_ketu": "गुरु-केतु युति",
            "shrapit": "श्रापित/शनि-केतु युति संकेत",
            "angarak": "अंगारक/मंगल-केतु युति संकेत",
            "vish": "विष योग", "kemadruma": "केमद्रुम योग"
        }.items() if key not in detected_keys],
        "rule_parameters": {
            "conjunction_orb_degrees": 8,
            "grahan_orb_degrees": 12,
            "manglik_houses_from_lagna_moon_venus": [1, 2, 4, 7, 8, 12],
            "manglik_d1_d9_are_cross_checks_not_automatic_cancellation": True,
            "kaalsarpa_rule": "सात पारंपरिक ग्रह राहु-केतु के एक ही अर्ध-चाप में हों",
            "kemadruma_exceptions_checked": [
                "चंद्र लग्न से केंद्र में", "ग्रह लग्न से केंद्र में",
                "ग्रह चंद्र से केंद्र में", "ग्रह चंद्र से 2/12 में"
            ]
        },
        "not_assessed": ["पितृ दोष का अंतिम निर्णय (एक सार्वभौमिक गणितीय नियम नहीं)",
                         "दशा-आधारित दोष", "विभिन्न क्षेत्रीय/परंपरागत दोष और अपवाद"],
        "d9_manglik_indicator": d9_manglik if d9_is_complete else None,
        "d9_manglik_flags": d9_manglik_flags if d9_is_complete else {},
        "navamsa_review": {
            "available": d9_is_complete,
            "manglik_placements": d9_manglik_placements,
            "manglik_indicator_in_d9": d9_manglik if d9_is_complete else None,
            "manglik_flags_in_d9": d9_manglik_flags if d9_is_complete else {},
            "manglik_d1_and_d9_both_indicated": (
                bool(manglik["traditional_indicator"] and d9_manglik)
                if d9_is_complete else None
            ),
            "manglik_cancellation_candidates": manglik_cancellation_candidates,
            "note": ("D9 केवल सहायक cross-check है। D9 में संकेत न मिलना D1 दोष को अपने-आप रद्द नहीं करता; सूचीबद्ध शमन-संकेत अंतिम दोष-भंग निर्णय नहीं हैं।" if d9_is_complete else "D9 डेटा इस रिपोर्ट में उपलब्ध/पूर्ण नहीं है; निष्कर्ष केवल D1 के आधार पर है।")
        },
        "note": ("ये चुने हुए D1 और D9 पारंपरिक संकेत हैं। अलग ग्रंथ/परंपरा में नियम और अपवाद बदलते हैं; ग्रह-बल, दृष्टि, युति, दशा और संपूर्ण कुंडली के बिना अंतिम निर्णय न मानें।" if d9_is_complete else "ये चुने हुए D1 पारंपरिक संकेत हैं। ग्रह-बल, दृष्टि, युति, दशा और संपूर्ण कुंडली के बिना अंतिम निर्णय न मानें।"),
    }



DOSHA_REMEDY_GUIDES: dict[str, dict[str, Any]] = {
    "manglik": {
        "simple": [
            "मंगलवार को अपनी श्रद्धा से हनुमान जी का स्मरण या हनुमान चालीसा पढ़ सकते हैं।",
            "क्रोध, जल्दबाजी और विवाद में संयम रखें; नियमित व्यायाम और अनुशासित दिनचर्या अपनाएँ।",
            "जरूरतमंद की मदद या भोजन-सेवा अपनी क्षमता के अनुसार करें।",
        ],
        "puja": [
            "साफ स्थान पर दीपक जलाकर शांत मन से हनुमान जी का स्मरण करें।",
            "हनुमान चालीसा या अपनी परंपरा का छोटा मंत्र श्रद्धा से पढ़ें।",
            "अंत में परिवार और सभी के कल्याण की प्रार्थना करें।",
            "यह वैकल्पिक भक्ति-विधि है; महँगी सामग्री, उपवास या विशेष अनुष्ठान आवश्यक नहीं।",
        ],
        "timing": "मंगलवार को करना चाहें तो कर सकते हैं। सटीक मुहूर्त जन्म-स्थान, तारीख और स्थानीय पंचांग के बिना नहीं बताया जाएगा।",
        "gemstone": "मूंगा मंगल को मजबूत करने वाला रत्न माना जाता है, लेकिन मंगल दोष का स्वतः निवारण नहीं है। कुंडली में मंगल शुभ है या अशुभ, यह पूरी तरह जाँचे बिना इसे न पहनें और खरीदने की सलाह नहीं दी जा रही।",
        "avoid": "सिर्फ इस एक संकेत के आधार पर मूंगा, महँगी पूजा या कोई रत्न न खरीदें।",
    },
    "nadi": {
        "simple": [
            "आपसी सम्मान, स्पष्ट संवाद और स्वास्थ्य/जीवनशैली से जुड़े वास्तविक प्रश्नों पर खुलकर बात करें।",
            "परंपरा मानते हों तो शिव-पार्वती का स्मरण या अपनी क्षमता के अनुसार सेवा कर सकते हैं।",
        ],
        "puja": [
            "घर या मंदिर में शिव-पार्वती का सामान्य पूजन श्रद्धा से करें।",
            "जल अर्पित करें, शांत मन से प्रार्थना करें और परिवारों के बीच सद्भाव रखें।",
            "नाड़ी दोष-भंग के नियम अलग-अलग परंपराओं में अलग हैं; पहले दोनों की पूरी कुंडली की समीक्षा आवश्यक है।",
        ],
        "timing": "किसी विशेष मुहूर्त का दावा यहाँ नहीं किया जा रहा। स्थान और तारीख के स्थानीय पंचांग से अलग गणना जरूरी है।",
        "gemstone": "नाड़ी दोष के निवारण के लिए कोई सार्वभौमिक रत्न निर्धारित नहीं है। कोई रत्न खरीदने की जरूरत नहीं बताई जा रही।",
        "avoid": "नाड़ी दोष के नाम पर डरकर विवाह या रिश्ता तय/रद्द न करें; यह पारंपरिक संकेत है, निश्चित परिणाम नहीं।",
    },
    "bhakoot": {
        "simple": [
            "परंपरा मानते हों तो शिव-पार्वती का स्मरण या प्रार्थना कर सकते हैं।",
            "रिश्ते में अपेक्षाएँ, धन, परिवार और भविष्य की योजनाएँ साफ-साफ साझा करें।",
        ],
        "puja": [
            "शिव-पार्वती का सामान्य पूजन श्रद्धा से करें और परिवार के कल्याण की प्रार्थना करें।",
            "अपनी क्षमता के अनुसार अन्नदान या किसी जरूरतमंद की मदद कर सकते हैं।",
            "दोष-भंग और ग्रह-स्वामियों की स्थिति पूरी कुंडली से जाँचे बिना विशेष अनुष्ठान तय न करें।",
        ],
        "timing": "सटीक शुभ समय के लिए दोनों के स्थान/समय और संबंधित दिन का स्थानीय पंचांग चाहिए; बिना गणना समय नहीं बताया जाएगा।",
        "gemstone": "भकूट दोष का कोई एक सार्वभौमिक रत्न-उपाय नहीं है। केवल इस स्कोर के आधार पर रत्न न खरीदें।",
        "avoid": "केवल भकूट स्कोर से वैवाहिक जीवन का निश्चित निष्कर्ष नहीं निकाला जा सकता।",
    },
    "yoni": {
        "simple": ["योनि कूट को केवल पारंपरिक प्रतीकात्मक तालिका समझें; आपसी सम्मान और संवाद अधिक महत्त्वपूर्ण हैं।"],
        "puja": ["इस संकेत के लिए कोई अनिवार्य पूजा निर्धारित नहीं है।"],
        "timing": "योनि कूट के लिए कोई सार्वभौमिक शुभ समय निर्धारित नहीं है।",
        "gemstone": "योनि कूट के आधार पर कोई रत्न सुझाया नहीं जाता।",
        "avoid": "केवल योनि स्कोर के कारण किसी रिश्ते के बारे में निर्णय न लें।",
    },
    "gana": {
        "simple": ["गण वर्गीकरण नक्षत्रों के पारंपरिक नाम हैं; इन्हें व्यक्ति के चरित्र का प्रमाण न मानें।"],
        "puja": ["गण संकेत के लिए कोई अनिवार्य पूजा निर्धारित नहीं है।"],
        "timing": "गण कूट के लिए कोई सार्वभौमिक शुभ समय निर्धारित नहीं है।",
        "gemstone": "गण कूट के आधार पर कोई रत्न सुझाया नहीं जाता।",
        "avoid": "गण नामों के आधार पर किसी व्यक्ति को अच्छा या बुरा न ठहराएँ।",
    },
    "kaalsarpa": {
        "simple": ["रोजमर्रा के कामों में नियमितता रखें और भय के बजाय व्यावहारिक योजना पर ध्यान दें।", "अपनी श्रद्धा से शिव जी का स्मरण या जरूरतमंद की मदद कर सकते हैं।"],
        "puja": ["शांत मन से शिव जी का सामान्य पूजन/प्रार्थना करें।", "जल अर्पित करना चाहें तो कर सकते हैं; कोई महँगा अनुष्ठान अनिवार्य नहीं।"],
        "timing": "विशेष मुहूर्त का दावा नहीं; स्थानीय पंचांग और व्यक्तिगत परंपरा के अनुसार ही देखें।",
        "gemstone": "कालसर्प संकेत के लिए कोई सार्वभौमिक रत्न नहीं। केवल इस आधार पर रत्न न पहनें।",
        "avoid": "डर के कारण महँगी कालसर्प पूजा या रत्न खरीदना जरूरी नहीं।"
    },
    "grahan": {
        "simple": ["ध्यान, प्रार्थना और नियमित दिनचर्या जैसे सरल अभ्यास चुन सकते हैं।", "महत्त्वपूर्ण फैसले तथ्यों और सलाह के आधार पर लें।"],
        "puja": ["अपनी आस्था के अनुसार सूर्य/चंद्र का स्मरण और सामान्य प्रार्थना करें।", "दान या सेवा अपनी क्षमता से करें; कोई खर्च अनिवार्य नहीं।"],
        "timing": "जन्म-कुंडली के संकेत से पूजा का निश्चित समय तय नहीं होता; तारीख/स्थान का पंचांग अलग चाहिए।",
        "gemstone": "ग्रहण योग के लिए एक निश्चित रत्न-उपाय नहीं है।",
        "avoid": "ग्रहण संकेत को बीमारी, दुर्भाग्य या निश्चित घटना की भविष्यवाणी न मानें।"
    },
    "guru_chandal": {
        "simple": ["सीखने, सलाह लेने और निर्णय से पहले जानकारी जाँचने की आदत रखें।", "अपनी क्षमता के अनुसार शिक्षा या भोजन-सेवा में सहयोग करें।"],
        "puja": ["गुरुवार को अपनी श्रद्धा से गुरु/विष्णु का स्मरण कर सकते हैं।", "अध्ययन, सदाचार और सेवा को प्राथमिकता दें।"],
        "timing": "गुरुवार एक पारंपरिक विकल्प है; व्यक्तिगत शुभ समय का दावा नहीं।",
        "gemstone": "पुखराज या गोमेद स्वतः इसका उपाय नहीं; पूरी कुंडली जाँचे बिना कोई रत्न न पहनें।",
        "avoid": "केवल गुरु-राहु युति के कारण पुखराज/गोमेद न खरीदें।"
    },
    "guru_ketu": {
        "simple": ["अध्ययन और निर्णय में धैर्य रखें; अनुभवी व्यक्ति से सलाह लें।", "ध्यान या प्रार्थना को वैकल्पिक अभ्यास रख सकते हैं।"],
        "puja": ["गुरुवार को अपनी श्रद्धा से गुरु/विष्णु का सामान्य स्मरण करें।", "शिक्षा या जरूरतमंद की मदद कर सकते हैं।"],
        "timing": "कोई सार्वभौमिक मुहूर्त नहीं; स्थानीय पंचांग और पूरी कुंडली आवश्यक है।",
        "gemstone": "गुरु-केतु युति के लिए कोई एक निश्चित रत्न निर्धारित नहीं।",
        "avoid": "केवल इस युति से रत्न या महँगी पूजा जरूरी नहीं होती।"
    },
    "shrapit": {
        "simple": ["काम में निरंतरता, जिम्मेदारी और धैर्य रखें।", "जरूरतमंद की व्यावहारिक मदद अपनी क्षमता से करें।"],
        "puja": ["शनिवार को अपनी श्रद्धा से शनि स्मरण या शांत प्रार्थना कर सकते हैं।", "सेवा और ईमानदार आचरण को प्राथमिकता दें।"],
        "timing": "शनिवार पारंपरिक विकल्प है; कोई निश्चित व्यक्तिगत मुहूर्त यहाँ नहीं बताया जा रहा।",
        "gemstone": "नीलम या गोमेद स्वतः उपाय नहीं; गलत रत्न की सलाह से बचें।",
        "avoid": "डर के कारण नीलम, तेल-अनुष्ठान या महँगी पूजा न खरीदें।"
    },
    "angarak": {
        "simple": ["गुस्से और जल्दबाजी में प्रतिक्रिया देने से पहले ठहरें।", "ऊर्जा को सुरक्षित व्यायाम, काम और सेवा में लगाएँ।"],
        "puja": ["मंगलवार को अपनी श्रद्धा से हनुमान जी का स्मरण कर सकते हैं।", "सामान्य प्रार्थना और सेवा पर्याप्त वैकल्पिक अभ्यास हैं।"],
        "timing": "मंगलवार पारंपरिक विकल्प है; व्यक्तिगत मुहूर्त की पुष्टि अलग गणना से होगी।",
        "gemstone": "मूंगा या गोमेद इस युति का सार्वभौमिक उपाय नहीं।",
        "avoid": "केवल अंगारक संकेत पर मूंगा/गोमेद न खरीदें।"
    },
    "kemadruma": {
        "simple": ["नियमित नींद, दिनचर्या और भरोसेमंद लोगों से बातचीत बनाए रखें।", "मन को स्थिर रखने के लिए ध्यान/प्रार्थना वैकल्पिक रूप से करें।"],
        "puja": ["सोमवार को अपनी श्रद्धा से शिव या चंद्र का स्मरण कर सकते हैं।", "परिवार के साथ समय और सेवा को प्राथमिकता दें।"],
        "timing": "सोमवार पारंपरिक विकल्प है; चंद्रबल और दोष-भंग की पूरी जाँच आवश्यक है।",
        "gemstone": "मोती पहनना स्वतः आवश्यक या सार्वभौमिक उपाय नहीं है।",
        "avoid": "चंद्रमा की स्थिति देखकर अकेले मोती न खरीदें; केमद्रुम के कई अपवाद हैं।"
    },
    "daily": {
        "simple": [
            "दिन के जरूरी काम लिखें, जल्दबाजी से बचें और बातचीत में धैर्य रखें।",
            "अपनी क्षमता के अनुसार किसी की मदद या सेवा करें।",
        ],
        "puja": [
            "अपनी आस्था के अनुसार इष्टदेव का संक्षिप्त स्मरण या प्रार्थना करें।",
            "साफ-सुथरे स्थान पर दीपक जलाना चाहें तो कर सकते हैं; यह अनिवार्य नहीं।",
        ],
        "timing": "यह सामान्य दैनिक मार्गदर्शन है। सटीक मुहूर्त के लिए आपकी लोकेशन और उस दिन का पंचांग अलग से निकालना होगा।",
        "gemstone": "दैनिक गोचर या एक दिन की राशि-भविष्यवाणी के आधार पर रत्न पहनने की सलाह नहीं दी जाती।",
        "avoid": "आज के राशिफल के कारण कोई महँगा रत्न या पूजा न खरीदें।",
    },
}

def remedy_levels_for(key: str) -> dict[str, Any]:
    guide = DOSHA_REMEDY_GUIDES.get(key, DOSHA_REMEDY_GUIDES["daily"])
    return {
        "free": guide["simple"],
        "puja": guide["puja"],
        "timing": guide["timing"],
        "gemstone": guide["gemstone"],
        "avoid": guide["avoid"],
        "disclaimer": "ये पारंपरिक/आस्थात्मक विकल्प हैं, वैज्ञानिक रूप से प्रमाणित इलाज या 100% परिणाम की गारंटी नहीं। कोई उपाय करना अनिवार्य नहीं है।",
    }



def calculate_birth_paya(moon_longitude: float, ascendant_longitude: float) -> dict[str, Any]:
    """Traditional North-Indian birth-paya convention: Moon sign counted from Lagna sign."""
    moon_sign_index = int(norm(moon_longitude) // 30.0)
    lagna_sign_index = int(norm(ascendant_longitude) // 30.0)
    moon_house_from_lagna = ((moon_sign_index - lagna_sign_index) % 12) + 1
    mapping = {
        1: ("स्वर्ण पाया", "सोना", "Swarna / Gold"),
        6: ("स्वर्ण पाया", "सोना", "Swarna / Gold"),
        11: ("स्वर्ण पाया", "सोना", "Swarna / Gold"),
        2: ("रजत पाया", "चाँदी", "Rajata / Silver"),
        5: ("रजत पाया", "चाँदी", "Rajata / Silver"),
        9: ("रजत पाया", "चाँदी", "Rajata / Silver"),
        3: ("ताम्र पाया", "ताँबा", "Tamra / Copper"),
        7: ("ताम्र पाया", "ताँबा", "Tamra / Copper"),
        10: ("ताम्र पाया", "ताँबा", "Tamra / Copper"),
        4: ("लौह पाया", "लोहा", "Lauha / Iron"),
        8: ("लौह पाया", "लोहा", "Lauha / Iron"),
        12: ("लौह पाया", "लोहा", "Lauha / Iron"),
    }
    label, metal, english = mapping[moon_house_from_lagna]
    return {
        "name": label, "metal": metal, "english": english,
        "moon_house_from_lagna": moon_house_from_lagna,
        "moon_sign": SIGNS[moon_sign_index], "lagna_sign": SIGNS[lagna_sign_index],
        "method": "चंद्र राशि को लग्न राशि से गिनकर Whole-sign पद्धति में पाया; 1/6/11 स्वर्ण, 2/5/9 रजत, 3/7/10 ताम्र, 4/8/12 लौह।",
        "note": "यह उत्तर भारतीय जन्म-पाया की एक प्रचलित पारंपरिक पद्धति है। कुछ पंचांग नक्षत्र-आधारित अलग पद्धति अपनाते हैं; पाया अपने-आप में दोष या अशुभता का प्रमाण नहीं है।",
    }


def norm(degrees: float) -> float:
    return degrees % 360.0


def sign_info(degrees: float) -> dict[str, Any]:
    value = norm(degrees)
    sign_index = int(value // 30)
    within = value % 30
    return {
        "sign": SIGNS[sign_index],
        "sign_index": sign_index,
        "degree": round(within, 8),
        "longitude": round(value, 8),
    }


def nakshatra_info(degrees: float) -> dict[str, Any]:
    span = 360.0 / 27.0
    value = norm(degrees)
    index = min(26, int(value / span))
    pada = min(4, int((value - index * span) / (span / 4)) + 1)
    return {"name": NAKSHATRAS[index], "number": index + 1, "pada": pada}


def nakshatra_boundary_note(degrees: float, threshold_degrees: float = 0.05) -> dict[str, Any] | None:
    """Return a birth-specific note only when the current Moon is near a pada boundary."""
    value = norm(degrees)
    pada_span = 360.0 / (27.0 * 4.0)
    position = value % pada_span
    distance = min(position, pada_span - position)
    if distance > threshold_degrees:
        return None
    info = nakshatra_info(value)
    return {
        "longitude": round(value, 8),
        "nakshatra": info["name"],
        "pada": info["pada"],
        "distance_to_boundary_degrees": round(distance, 8),
        "threshold_degrees": threshold_degrees,
        "text": (
            f"चंद्र longitude {value:.6f}° पर {info['name']} चरण {info['pada']} "
            f"की पाद-सीमा से लगभग {distance:.4f}° दूर है; जन्म समय में थोड़ा अंतर "
            "होने पर चरण बदल सकता है।"
        ),
    }


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "PRINCE ASTRO API"}

@app.get("/api/locations/search")
def search_locations(q: str = Query(min_length=2, max_length=100),
                     limit: int = Query(default=20, ge=1, le=50)) -> dict[str, Any]:
    """Search the optional locally imported worldwide GeoNames directory."""
    return {"results": search_location_directory(q, limit), "source": "GeoNames local gazetteer"}


def _geocoder_match_score(candidate: dict[str, Any], requested_parts: list[str]) -> tuple[int, int]:
    """Score a geocoder result against city, state and country query components."""
    address = candidate.get("address") or candidate.get("properties") or {}
    values = [str(candidate.get("display_name") or "")]
    if isinstance(address, dict):
        values.extend(str(value) for value in address.values() if value)
    haystack = " | ".join(values).casefold()
    matched = sum(1 for part in requested_parts if part.casefold() in haystack)
    return (int(matched == len(requested_parts)), matched)


def _geocoder_match_score(candidate: dict[str, Any], requested_parts: list[str]) -> tuple[int, int]:
    """Score geocoder candidates against every supplied location component."""
    address = candidate.get("address") or candidate.get("properties") or {}
    values = [str(candidate.get("display_name") or ""), str(candidate.get("name") or "")]
    if isinstance(address, dict):
        values.extend(str(value) for value in address.values() if value)
    haystack = " | ".join(values).casefold()
    matched = sum(1 for part in requested_parts if part.casefold() in haystack)
    return (int(matched == len(requested_parts)), matched)


def _open_meteo_birthplace(place: str, requested_parts: list[str]) -> dict[str, Any] | None:
    """Last-resort free geocoder; searches the city token and validates state/country."""
    city = place.split(",")[0].strip()
    if not city:
        return None
    url = (
        "https://geocoding-api.open-meteo.com/v1/search?name="
        + quote(city) + "&count=10&language=en&format=json"
    )
    request = Request(
        url,
        headers={"User-Agent": "PrinceAstro/1.0 (birth chart location lookup)", "Accept": "application/json"}
    )
    with urlopen(request, timeout=12) as response:
        payload = json.loads(response.read().decode("utf-8"))
    results = payload.get("results") or []
    candidates = []
    for item in results:
        if not isinstance(item, dict) or item.get("latitude") is None or item.get("longitude") is None:
            continue
        label_parts = [item.get("name"), item.get("admin1"), item.get("country")]
        label = ", ".join(str(part) for part in label_parts if part)
        candidate = {
            "lat": str(item["latitude"]),
            "lon": str(item["longitude"]),
            "display_name": label or place,
            "address": {
                "city": item.get("name"),
                "state": item.get("admin1"),
                "country": item.get("country"),
            },
            "timezone": item.get("timezone"),
        }
        score = _geocoder_match_score(candidate, requested_parts)
        # When a state or country was supplied, require every part to match.
        if score[0]:
            candidates.append((score, candidate))
    if not candidates:
        return None
    candidates.sort(key=lambda value: value[0], reverse=True)
    return candidates[0][1]


def format_birthplace_display(location: dict[str, Any] | None, fallback: str) -> str:
    """Format birthplace as locality, district, state and omit postal codes."""
    location = location if isinstance(location, dict) else {}
    address = location.get("address") if isinstance(location.get("address"), dict) else {}
    properties = location.get("properties") if isinstance(location.get("properties"), dict) else {}
    locality = (address.get("village") or address.get("town") or address.get("city")
                or address.get("municipality") or address.get("hamlet") or address.get("name")
                or properties.get("city") or properties.get("town")
                or properties.get("village") or properties.get("name"))
    parts = [re.sub(r"\b\d{5,6}\b", "", part).strip()
             for part in str(fallback or "").split(",")]
    parts = [part for part in parts if part]
    parts = [part for part in parts if not (part.isdigit() and len(part) in {5, 6})]
    if not locality and parts:
        locality = parts[0]
    district = (address.get("state_district") or address.get("district") or address.get("county")
                or properties.get("district") or properties.get("county"))
    state = address.get("state") or properties.get("state")
    known_countries = {"india", "united states", "united states of america", "usa", "canada", "united kingdom", "uk", "australia", "new zealand"}
    has_country_suffix = bool(parts and parts[-1].casefold() in known_countries)
    if has_country_suffix:
        if not state and len(parts) >= 2:
            state = parts[-2]
        if not district and len(parts) >= 4:
            district = parts[-3]
    else:
        if not district and len(parts) >= 3:
            district = parts[1]
        if not state and len(parts) >= 2:
            state = parts[-1]
    result = []
    for value in (locality, district, state):
        if value and str(value).strip() and str(value).strip().casefold() not in {x.casefold() for x in result}:
            result.append(str(value).strip())
    return ", ".join(result) if result else ", ".join(parts[:3]) or str(fallback or "स्थान उपलब्ध नहीं").strip()


def geocode_birthplace(place: str) -> dict[str, Any]:
    """Resolve village/city inputs with Nominatim, Photon, then Open-Meteo fallback."""
    cleaned_place = ", ".join(part.strip() for part in place.split(",") if part.strip())
    if not cleaned_place:
        raise ValueError("कृपया जन्मस्थान का गाँव या शहर लिखें।")
    requested_parts = [part.casefold() for part in cleaned_place.split(",") if part.strip()]
    query = quote(cleaned_place, safe=",")
    nominatim = Request(
        "https://nominatim.openstreetmap.org/search?q=" + query + "&format=jsonv2&addressdetails=1&limit=10",
        headers={"User-Agent": "PrinceAstro/1.0 (birth chart location lookup)", "Accept": "application/json"}
    )
    try:
        with urlopen(nominatim, timeout=12) as response:
            matches = json.loads(response.read().decode("utf-8"))
        if matches:
            ranked = sorted(
                (item for item in matches if isinstance(item, dict)),
                key=lambda item: _geocoder_match_score(item, requested_parts),
                reverse=True,
            )
            if ranked and _geocoder_match_score(ranked[0], requested_parts)[0]:
                return ranked[0]
    except Exception:
        pass

    photon = Request(
        "https://photon.komoot.io/api/?q=" + query + "&limit=10",
        headers={"User-Agent": "PrinceAstro/1.0 (birth chart location lookup)", "Accept": "application/json"}
    )
    try:
        with urlopen(photon, timeout=12) as response:
            result = json.loads(response.read().decode("utf-8"))
        ranked_features = []
        for feature in result.get("features") or []:
            if not isinstance(feature, dict):
                continue
            coordinates = feature.get("geometry", {}).get("coordinates", [])
            properties = feature.get("properties", {})
            if len(coordinates) < 2:
                continue
            label = ", ".join(str(properties[k]) for k in
                              ("name", "city", "state", "country")
                              if properties.get(k))
            candidate = {
                "lat": str(coordinates[1]), "lon": str(coordinates[0]),
                "display_name": label or cleaned_place, "address": properties,
            }
            score = _geocoder_match_score(candidate, requested_parts)
            if score[0]:
                ranked_features.append((score, candidate))
        if ranked_features:
            ranked_features.sort(key=lambda item: item[0], reverse=True)
            return ranked_features[0][1]
    except Exception:
        pass

    try:
        fallback = _open_meteo_birthplace(cleaned_place, requested_parts)
        if fallback:
            return fallback
    except Exception:
        pass

    raise ValueError(
        "जन्मस्थान नहीं मिला। गाँव/शहर का नाम सही लिखें; बेहतर परिणाम के लिए "
        "City, State, Country दें (उदाहरण: Medak, Telangana, India)।"
    )

class AvkahadaRequest(BaseModel):
    request_id: str | None = Field(default=None, max_length=100)
    birth_date: date
    birth_time: time | None = None
    place: str | None = Field(default=None, max_length=180)
    timezone_name: str | None = Field(default=None, max_length=80)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    time_is_approximate: bool = False


@app.post("/api/avkahada")
def calculate_avkahada(payload: AvkahadaRequest) -> dict[str, Any]:
    """Find Moon rashi, nakshatra/pada and Avkahada naming syllable."""
    try:
        if payload.birth_date > datetime.now(ZoneInfo("Asia/Kolkata")).date():
            raise ValueError("जन्म तारीख भविष्य की नहीं हो सकती।")
        if payload.birth_date.year < 1800:
            raise ValueError("इस संस्करण में 1800 से पहले की तारीख समर्थित नहीं है।")
        if not (payload.place or "").strip() and payload.latitude is None:
            raise ValueError("कृपया जन्म का गाँव या शहर लिखें। निर्देशांक भरने की जरूरत नहीं है।")
        if (payload.latitude is None) != (payload.longitude is None):
            raise ValueError("Latitude और longitude दोनों साथ दें।")

        latitude, longitude = payload.latitude, payload.longitude
        resolved_place = (payload.place or "").strip() or None
        resolved_location = None
        timezone_source = "user supplied" if payload.timezone_name else "fallback"
        if latitude is None and resolved_place:
            try:
                location = geocode_birthplace(resolved_place)
                resolved_location = location
                latitude, longitude = float(location["lat"]), float(location["lon"])
                resolved_place = format_birthplace_display(location, resolved_place)
            except Exception:
                if not payload.timezone_name:
                    raise
                resolved_place = resolved_place + " (coordinates unavailable; supplied timezone used)"
        if latitude is not None:
            if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                raise ValueError("जन्मस्थान के निर्देशांक मान्य नहीं हैं।")
            detected_timezone = resolve_timezone(latitude, longitude)
        else:
            detected_timezone = None

        timezone_name = payload.timezone_name or detected_timezone or "Asia/Kolkata"
        if not payload.timezone_name and detected_timezone:
            timezone_source = "coordinates lookup"
        elif not payload.timezone_name and not detected_timezone:
            timezone_source = "Asia/Kolkata fallback"
        zone = ZoneInfo(timezone_name)

        used_time = payload.birth_time or time(12, 0)
        local_dt, dst_ambiguous = resolve_birth_datetime(
            payload.birth_date, used_time, timezone_name
        )
        utc_dt = local_dt.astimezone(timezone.utc)
        hour = (utc_dt.hour + utc_dt.minute / 60 + utc_dt.second / 3600
                + utc_dt.microsecond / 3_600_000_000)
        jd = swe.julday(utc_dt.year, utc_dt.month, utc_dt.day, hour, swe.GREG_CAL)
        swe.set_sid_mode(swe.SIDM_LAHIRI)
        moon_values, returned_flags = swe.calc_ut(jd, swe.MOON, FLAGS)
        moon_longitude = norm(moon_values[0])
        moon_sign = sign_info(moon_longitude)
        nakshatra = nakshatra_info(moon_longitude)
        syllable = naming_syllable(nakshatra["number"], nakshatra["pada"])
        birth_paya = None
        if latitude is not None and longitude is not None:
            _, birth_angles = swe.houses_ex(jd, latitude, longitude, b"W", swe.FLG_SIDEREAL)
            birth_paya = calculate_birth_paya(moon_longitude, float(birth_angles[0]))

        warnings = []
        if payload.birth_time is None:
            warnings.append(
                "जन्म समय नहीं दिया गया; गणना में स्थानीय दोपहर 12:00 का अनुमान लिया गया है। "
                "चंद्रमा के नक्षत्र-पाद और नामकरण अक्षर में बदलाव हो सकता है।"
            )
        elif payload.time_is_approximate:
            warnings.append(
                "जन्म समय अनुमानित है; वास्तविक समय के अनुसार चंद्रमा का पाद और नामकरण अक्षर बदल सकता है।"
            )
        if dst_ambiguous:
            warnings.append("इस स्थान पर घड़ी का समय दो बार आया था; पहली occurrence ली गई है।")
        if timezone_source == "Asia/Kolkata fallback":
            warnings.append("स्थान/समय-क्षेत्र नहीं मिला; Asia/Kolkata fallback लिया गया है। परिणाम जाँचें।")
        if not resolved_place and latitude is None:
            warnings.append("जन्म स्थान या निर्देशांक नहीं दिए गए; केवल दिए गए/डिफ़ॉल्ट समय-क्षेत्र से गणना हुई है।")

        resolved_place = format_birthplace_display(resolved_location, resolved_place or payload.place or "")
        request_id = payload.request_id or uuid.uuid4().hex
        cache_key = request_cache_key(
            request_id, payload.birth_date.isoformat(), used_time.isoformat(),
            resolved_place, latitude, longitude,
        )
        return {
            "request_id": request_id,
            "cache_key": cache_key,
            "birth_date": payload.birth_date.isoformat(),
            "birth_time_used": used_time.isoformat(),
            "birth_time_was_supplied": payload.birth_time is not None,
            "time_is_approximate": payload.time_is_approximate or payload.birth_time is None,
            "resolved_place": resolved_place or "स्थान उपलब्ध नहीं",
            "coordinates": {"latitude": latitude, "longitude": longitude} if latitude is not None else None,
            "timezone": zone.key,
            "timezone_source": timezone_source,
            "utc_datetime": utc_dt.isoformat(),
            "moon": {
                **moon_sign,
                "nakshatra": nakshatra,
                "longitude": round(moon_longitude, 8),
                "ephemeris_source": ephemeris_source(returned_flags),
            },
            "boundary_note": nakshatra_boundary_note(moon_longitude),
            "naming_syllable": syllable,
            "birth_paya": birth_paya,
            "naming_syllables": [naming_syllable(nakshatra["number"], pada) for pada in range(1, 5)],
            "rashi_naming_syllables": [
                naming_syllable((moon_sign["sign_index"] * 9 + offset) // 4 + 1,
                                (moon_sign["sign_index"] * 9 + offset) % 4 + 1)
                for offset in range(9)
            ],
            "warnings": warnings,
            "calculation_note": "निरयन चंद्र स्थिति, लाहिड़ी अयनांश और 27 समान नक्षत्रों/प्रत्येक के चार पाद की गणना। अक्षर सामान्य अवकहड़ा चक्र परंपरा के अनुसार है; क्षेत्रीय रूपांतर संभव हैं।",
        }
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Avkahada calculation failed: {exc}") from exc

@app.post("/api/profile/rashi")
def calculate_profile_rashi(payload: AvkahadaRequest, request: FastAPIRequest) -> dict[str, Any]:
    """Profile-only birth calculation; requires a short-lived verified Indian-phone session."""
    secret = _profile_session_secret()
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    phone = _verify_profile_session(token.strip(), secret) if scheme.lower() == "bearer" else None
    if not phone:
        raise HTTPException(status_code=401, detail="Profile session मान्य नहीं है। मोबाइल OTP दोबारा verify करें।")
    return calculate_avkahada(payload)



@app.post("/api/kundli")
def create_kundli(payload: KundliRequest) -> dict[str, Any]:
    try:
        # Validate independently for every person; name/gender never alter astronomy.
        if not payload.name.strip():
            raise ValueError("कृपया नाम भरें।")
        if payload.birth_date > datetime.now(ZoneInfo("Asia/Kolkata")).date():
            raise ValueError("जन्म तारीख भविष्य की नहीं हो सकती।")
        if payload.birth_date.year < 1800:
            raise ValueError("इस संस्करण में 1800 से पहले की तारीख समर्थित नहीं है।")
        if payload.gender and payload.gender not in {"पुरुष", "महिला", "अन्य"}:
            raise ValueError("लिंग का विकल्प मान्य नहीं है।")

        # Prefer coordinates selected from the worldwide village/city autocomplete.
        # Fall back to server-side geocoding for manually typed place names.
        if (payload.latitude is None) != (payload.longitude is None):
            raise ValueError("Latitude और longitude दोनों साथ दें।")
        if payload.latitude is not None:
            latitude = float(payload.latitude)
            birth_longitude = float(payload.longitude)
            selected_place = {
                "lat": str(latitude), "lon": str(birth_longitude),
                "display_name": payload.place,
            }
        else:
            selected_place = geocode_birthplace(payload.place)
            latitude = float(selected_place["lat"])
            birth_longitude = float(selected_place["lon"])
        if not (-90 <= latitude <= 90 and -180 <= birth_longitude <= 180):
            raise ValueError("जन्मस्थान के निर्देशांक मान्य नहीं हैं।")
        display_place = format_birthplace_display(selected_place, payload.place)
        timezone_name = resolve_timezone(latitude, birth_longitude)
        if not timezone_name:
            raise ValueError("इस जन्मस्थान का समय-क्षेत्र निर्धारित नहीं हो पाया।")
        local_dt, dst_ambiguous = resolve_birth_datetime(
            payload.birth_date, payload.birth_time, timezone_name
        )
        utc_dt = local_dt.astimezone(timezone.utc)
        hour = (utc_dt.hour + utc_dt.minute / 60 + utc_dt.second / 3600
                + utc_dt.microsecond / 3_600_000_000)
        jd = swe.julday(utc_dt.year, utc_dt.month, utc_dt.day, hour, swe.GREG_CAL)

        swe.set_sid_mode(swe.SIDM_LAHIRI)
        ayanamsha_flags, ayanamsha = swe.get_ayanamsa_ex_ut(
            jd, swe.FLG_SWIEPH | swe.FLG_SPEED
        )
        planets, longitudes, planet_sources = calculate_planet_positions(jd)

        # Whole-sign D1 remains the displayed house convention. Placidus cusps are
        # supplementary only; at extreme latitudes Swiss Ephemeris may not define them.
        whole_sign_cusps, angles = swe.houses_ex(
            jd, latitude, birth_longitude, b"W", swe.FLG_SIDEREAL
        )
        try:
            placidus_cusps, _ = swe.houses_ex(
                jd, latitude, birth_longitude, b"P", swe.FLG_SIDEREAL
            )
            house_cusps = [sign_info(float(cusp)) for cusp in placidus_cusps]
            house_cusps_system = "Placidus (sidereal Lahiri), supplementary reference"
        except Exception:
            house_cusps = [sign_info(float(cusp)) for cusp in whole_sign_cusps]
            house_cusps_system = "Whole-sign fallback; Placidus unavailable at this latitude"
        ascendant = norm(angles[0])
        mc = norm(angles[1])
        geometric_ascendant = calculate_ascendant_geometric_check(
            jd, latitude, birth_longitude, ayanamsha
        )
        ascendant_check_difference = abs(
            (geometric_ascendant - ascendant + 180.0) % 360.0 - 180.0
        )
        delta_t_seconds = swe.deltat(jd) * 86400.0
        tithi_result = calculate_tithi(longitudes["सूर्य"], longitudes["चंद्र"])
        manglik = manglik_assessment(planets, int(ascendant // 30))
        navamsa = build_navamsa_chart(planets, ascendant)

        request_id = payload.request_id or uuid.uuid4().hex
        cache_key = request_cache_key(
            request_id, payload.name, payload.birth_date.isoformat(),
            payload.birth_time.isoformat(), display_place, latitude, birth_longitude,
        )
        return {
            "name": payload.name.strip(),
            "request_id": request_id,
            "cache_key": cache_key,
            "gender": payload.gender,
            "birth_date": payload.birth_date.isoformat(),
            "birth_time": payload.birth_time.isoformat(),
            "system": "निरयन (Lahiri ayanamsha)",
            "birthplace": display_place,
            "resolved_place": display_place,
            "request_id": payload.request_id,
            "resolved_coordinates": {"latitude": latitude, "longitude": birth_longitude},
            "timezone": timezone_name,
            "utc_datetime": utc_dt.isoformat(),
            "julian_day_ut": round(jd, 8),
            "julian_day_tt": round(jd + swe.deltat(jd), 8),
            "delta_t_seconds": round(delta_t_seconds, 3),
            "local_utc_offset_minutes": int(local_dt.utcoffset().total_seconds() // 60),
            "local_utc_offset_seconds": int(local_dt.utcoffset().total_seconds()),
            "ayanamsha_degrees": round(ayanamsha, 8),
            "ayanamsha_source": ephemeris_source(ayanamsha_flags),
            "dst_ambiguous_local_time": dst_ambiguous,
            "ascendant": {**sign_info(ascendant), "nakshatra": nakshatra_info(ascendant),
                          "degree_dms": degree_components(ascendant)},
            "ascendant_geometric_cross_check": {
                "longitude": round(geometric_ascendant, 8),
                "difference_degrees": round(ascendant_check_difference, 8),
                "within_0_02_degree": ascendant_check_difference <= 0.02,
                "method": "Spherical horizon/ecliptic intersection using local apparent sidereal time; geometry cross-check, not a second ephemeris engine."
            },
            "midheaven": sign_info(mc),
            "navamsa": navamsa,
            "moon_sign": sign_info(longitudes["चंद्र"])["sign"],
            "moon_nakshatra": nakshatra_info(longitudes["चंद्र"]),
            "moon_boundary_note": nakshatra_boundary_note(longitudes["चंद्र"]),
            "birth_paya": calculate_birth_paya(longitudes["चंद्र"], ascendant),
            "tithi": tithi_result,
            "planets": [
                {**planet, "degree_dms": degree_components(planet["longitude"]),
                 "house": ((planet["sign_index"] - int(ascendant // 30)) % 12) + 1}
                for planet in planets
            ],
            "house_cusps": [
                {**sign_info(float(cusp)), "house": index + 1,
                 "degree_dms": degree_components(float(cusp))}
                for index, cusp in enumerate(placidus_cusps if house_cusps_system.startswith("Placidus") else whole_sign_cusps)
            ],
            "house_cusps_system": house_cusps_system,
            "whole_sign_house_cusps": [
                {**sign_info(float(cusp)), "house": index + 1,
                 "degree_dms": degree_components(float(cusp))}
                for index, cusp in enumerate(whole_sign_cusps)
            ],
            "ephemeris_verification": {
                "engine": "PySwissEph / Swiss Ephemeris calculation library",
                "planet_sources": planet_sources,
                "ayanamsha_source": ephemeris_source(ayanamsha_flags),
                "all_planets_use_swiss_ephemeris": all(
                    source == "Swiss Ephemeris" for source in planet_sources.values()
                ),
                "all_planets_use_swiss_ephemeris_files": all(
                    source == "Swiss Ephemeris" for source in planet_sources.values()
                ),
                "note": "The library can fall back to its built-in Moshier algorithm when Swiss .se1 files are not installed. The actual returned source is reported per body; do not describe a Moshier result as a Swiss-file result."
            },
            "house_signs": [
                {"house": house, "sign": SIGNS[(int(ascendant // 30) + house - 1) % 12]}
                for house in range(1, 13)
            ],
            "house_planets": [
                {"house": house, "sign": SIGNS[(int(ascendant // 30) + house - 1) % 12],
                 "planets": [p["name"] for p in planets
                             if ((p["sign_index"] - int(ascendant // 30)) % 12) + 1 == house]}
                for house in range(1, 13)
            ],
            "manglik": manglik,
            "dosha_assessment": build_kundli_dosha_assessment(manglik, [
                {**planet, "house": ((planet["sign_index"] - int(ascendant // 30)) % 12) + 1}
                for planet in planets
            ], int(ascendant // 30), navamsa),
            "chart_method": "D1 whole-sign house mapping from sidereal Lahiri Lagna; Placidus cusps are supplementary only and fall back to whole-sign cusps where unavailable.",
            "calculation_note": "गणना निरयन राशि-पद्धति और लाहिड़ी अयनांश पर आधारित है। परिणाम जन्म समय, जन्मस्थान के निर्देशांक और स्थानीय समय-क्षेत्र की शुद्धता पर निर्भर करते हैं।"
        }
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Kundli calculation failed: {exc}") from exc





class KundliMatchRequest(BaseModel):
    male: KundliRequest
    female: KundliRequest


# Ashtakoota tables: one explicit North-Indian convention based on
# Muhurta Chintamani / Maniprabha. Directional matrices use bride rows,
# groom columns. The website's male input is groom and female input is bride.
_GANA = [
    "देव", "मनुष्य", "राक्षस", "मनुष्य", "देव", "मनुष्य",
    "देव", "देव", "राक्षस", "राक्षस", "मनुष्य", "मनुष्य",
    "देव", "राक्षस", "देव", "राक्षस", "देव", "राक्षस",
    "राक्षस", "मनुष्य", "मनुष्य", "देव", "राक्षस", "राक्षस",
    "मनुष्य", "मनुष्य", "देव"
]
_YONI = [
    "घोड़ा","हाथी","भेड़","सर्प","सर्प","कुत्ता","बिल्ली","भेड़","बिल्ली",
    "चूहा","चूहा","गाय","भैंस","बाघ","भैंस","बाघ","हिरण","हिरण","कुत्ता",
    "बंदर","नेवला","बंदर","सिंह","घोड़ा","सिंह","गाय","हाथी"
]
_NADI = [
    "आदि","मध्य","अंत्य","अंत्य","मध्य","आदि","आदि","मध्य","अंत्य",
    "अंत्य","मध्य","आदि","आदि","मध्य","अंत्य","अंत्य","मध्य","आदि",
    "आदि","मध्य","अंत्य","अंत्य","मध्य","आदि","आदि","मध्य","अंत्य"
]
_SIGN_LORD = ["मंगल","शुक्र","बुध","चंद्र","सूर्य","बुध","शुक्र","मंगल","गुरु","शनि","शनि","गुरु"]
_FRIENDS = {
    "सूर्य": {"मित्र": {"चंद्र","मंगल","गुरु"}, "सम": {"बुध"}, "शत्रु": {"शुक्र","शनि"}},
    "चंद्र": {"मित्र": {"सूर्य","बुध"}, "सम": {"मंगल","गुरु","शुक्र","शनि"}, "शत्रु": set()},
    "मंगल": {"मित्र": {"सूर्य","चंद्र","गुरु"}, "सम": {"शुक्र","शनि"}, "शत्रु": {"बुध"}},
    "बुध": {"मित्र": {"सूर्य","शुक्र"}, "सम": {"मंगल","गुरु","शनि"}, "शत्रु": {"चंद्र"}},
    "गुरु": {"मित्र": {"सूर्य","चंद्र","मंगल"}, "सम": {"शनि"}, "शत्रु": {"बुध","शुक्र"}},
    "शुक्र": {"मित्र": {"बुध","शनि"}, "सम": {"मंगल","गुरु"}, "शत्रु": {"सूर्य","चंद्र"}},
    "शनि": {"मित्र": {"बुध","शुक्र"}, "सम": {"गुरु"}, "शत्रु": {"सूर्य","चंद्र","मंगल"}},
}
_VARNA = ["क्षत्रिय","वैश्य","शूद्र","ब्राह्मण","क्षत्रिय","वैश्य",
          "शूद्र","ब्राह्मण","क्षत्रिय","वैश्य","शूद्र","ब्राह्मण"]
# Whole-sign Vashya convention: Sagittarius and Capricorn are not split by degree.
_VASHYA = ["चतुष्पद","चतुष्पद","द्विपद","जलचर","चतुष्पद","द्विपद",
           "द्विपद","कीट","द्विपद","चतुष्पद","द्विपद","जलचर"]
_VASHYA_GROUPS = ["चतुष्पद","द्विपद","जलचर","कीट"]
# Bride rows, groom columns.
_VASHYA_SCORE = [
    [2, 1, 1, 0],
    [1, 2, 0.5, 1],
    [1, 0.5, 2, 1],
    [0, 1, 1, 2],
]
_YONI_ANIMALS = ["घोड़ा","भैंस","सिंह","हाथी","भेड़","बंदर","नेवला",
                 "सर्प","हिरण","कुत्ता","बिल्ली","चूहा","बाघ","गाय"]
# 14 x 14 traditional table, bride's animal as row and groom's as column.
_YONI_SCORE = [
    [4,0,1,1,3,2,2,2,2,2,2,2,1,2],
    [0,4,1,1,3,2,2,1,2,2,2,2,1,3],
    [1,1,4,0,1,1,1,2,1,1,1,2,1,1],
    [1,2,0,4,1,1,2,2,2,1,1,2,1,1],
    [2,3,1,1,4,0,3,1,3,2,1,2,1,3],
    [2,2,1,1,0,4,2,1,2,1,2,2,1,2],
    [2,2,1,2,3,2,4,0,2,1,2,2,1,2],
    [1,1,2,2,1,1,0,4,1,1,1,1,2,1],
    [2,2,1,2,3,2,2,1,4,0,2,2,1,2],
    [2,2,1,1,2,1,1,1,0,4,1,1,1,1],
    [2,2,1,1,1,2,2,1,2,1,4,0,3,2],
    [2,2,2,2,2,2,2,1,2,1,0,4,2,2],
    [1,1,1,1,1,1,1,2,1,1,3,2,4,0],
    [2,3,1,1,3,2,2,1,2,1,2,2,0,4],
]
_GANA_SCORE = {
    # Rows are bride, columns are groom.
    "देव": {"देव": 6, "मनुष्य": 4, "राक्षस": 2},
    "मनुष्य": {"देव": 5, "मनुष्य": 6, "राक्षस": 1},
    "राक्षस": {"देव": 0, "मनुष्य": 0, "राक्षस": 6},
}
def _relationship(first: str, second: str) -> str:
    if first == second:
        return "same"
    for relation in ("मित्र", "सम", "शत्रु"):
        if second in _FRIENDS[first][relation]:
            return relation
    return "सम"

def _lords_mutual_friends(first: str, second: str) -> bool:
    return (first == second or
            (_relationship(first, second) == "मित्र" and
             _relationship(second, first) == "मित्र"))

def _adult_on(date_of_birth: date, today: date) -> bool:
    return (today.year, today.month, today.day) >= (
        date_of_birth.year + 18, date_of_birth.month, date_of_birth.day)

def _koota(name: str, score: float, maximum: float, detail: str) -> dict[str, Any]:
    return {"name": name, "score": score, "maximum": maximum, "detail": detail}

def ashtakoota_match(male: dict[str, Any], female: dict[str, Any]) -> dict[str, Any]:
    """Compute an explicit traditional 36-point Ashtakoota table.

    The male input is treated as groom and female input as bride because
    Varna, Gana, Vashya and selected Yoni tables are directional.
    """
    mi = male["moon_nakshatra"]["number"] - 1
    fi = female["moon_nakshatra"]["number"] - 1
    if not (0 <= mi < 27 and 0 <= fi < 27):
        raise ValueError("अष्टकूट के लिए दोनों नक्षत्र क्रमांक 1 से 27 के बीच होने चाहिए।")
    mmoon = next(p["sign_index"] for p in male["planets"] if p["name"] == "चंद्र")
    fmoon = next(p["sign_index"] for p in female["planets"] if p["name"] == "चंद्र")
    mplanet = next(p for p in male["planets"] if p["name"] == "चंद्र")
    fplanet = next(p for p in female["planets"] if p["name"] == "चंद्र")
    mpada = int(male["moon_nakshatra"].get("pada", mplanet.get("nakshatra", {}).get("pada", 0)) or 0)
    fpada = int(female["moon_nakshatra"].get("pada", fplanet.get("nakshatra", {}).get("pada", 0)) or 0)

    varna_order = {"ब्राह्मण": 4, "क्षत्रिय": 3, "वैश्य": 2, "शूद्र": 1}
    varna = 1.0 if varna_order[_VARNA[mmoon]] >= varna_order[_VARNA[fmoon]] else 0.0

    bride_vashya, groom_vashya = _VASHYA[fmoon], _VASHYA[mmoon]
    vashya = _VASHYA_SCORE[_VASHYA_GROUPS.index(bride_vashya)][_VASHYA_GROUPS.index(groom_vashya)]

    def tara_score(start: int, end: int) -> float:
        count = (end - start) % 27 + 1
        remainder = count % 9
        return 0.0 if remainder in {3, 5, 7} else 1.5
    tara_forward = tara_score(fi, mi)
    tara_reverse = tara_score(mi, fi)
    tara = tara_forward + tara_reverse

    bride_yoni, groom_yoni = _YONI[fi], _YONI[mi]
    yoni = float(_YONI_SCORE[_YONI_ANIMALS.index(bride_yoni)][_YONI_ANIMALS.index(groom_yoni)])
    gana = float(_GANA_SCORE[_GANA[fi]][_GANA[mi]])

    nadi_same = _NADI[mi] == _NADI[fi]
    same_nakshatra = mi == fi
    nadi_exception_reasons = []
    if nadi_same and mmoon == fmoon and not same_nakshatra:
        nadi_exception_reasons.append("दोनों की चंद्र राशि समान, लेकिन जन्म नक्षत्र अलग हैं")
    if nadi_same and same_nakshatra and mpada and fpada and mpada != fpada:
        nadi_exception_reasons.append("जन्म नक्षत्र समान है, लेकिन चरण अलग हैं")
    if nadi_same and same_nakshatra and mmoon != fmoon:
        nadi_exception_reasons.append("जन्म नक्षत्र समान है, लेकिन चंद्र राशियाँ अलग हैं")
    nadi_dosha = nadi_same and not nadi_exception_reasons

    distance = (fmoon - mmoon) % 12 + 1
    reverse_distance = (mmoon - fmoon) % 12 + 1
    bhakoot_dosha_present = (distance, reverse_distance) in {(2,12),(5,9),(6,8)}
    ml, fl = _SIGN_LORD[mmoon], _SIGN_LORD[fmoon]
    groom_to_bride = _relationship(ml, fl)
    bride_to_groom = _relationship(fl, ml)
    if ml == fl:
        maitri = 5.0
    else:
        ranks = {"मित्र": 2, "सम": 1, "शत्रु": 0}
        pair = tuple(sorted((ranks[groom_to_bride], ranks[bride_to_groom])))
        maitri = {(2,2):5.0,(1,2):4.0,(1,1):3.0,(0,2):2.0,(0,1):1.0,(0,0):0.0}[pair]

    bhakoot_exception_reasons = []
    if bhakoot_dosha_present and not nadi_same:
        if ml == fl:
            bhakoot_exception_reasons.append("दोनों चंद्र राशियों के स्वामी एक ही ग्रह हैं")
        if _lords_mutual_friends(ml, fl):
            bhakoot_exception_reasons.append("दोनों चंद्र राशि स्वामी परस्पर मित्र हैं")
        if tara == 3.0:
            bhakoot_exception_reasons.append("तारा कूट में पूरे 3 अंक मिले हैं")
        groom_sign_vashya = ((mmoon in {2, 5, 6} and fmoon != 4) or
                             (mmoon == 4 and fmoon != 7))
        if groom_sign_vashya:
            bhakoot_exception_reasons.append("वधू की चंद्र राशि वर की चंद्र राशि के प्रति पारंपरिक वश्य नियम में आती है")
    bhakoot_dosha = bhakoot_dosha_present and not bhakoot_exception_reasons
    bhakoot = 0.0 if bhakoot_dosha_present else 7.0

    gana_dosha_present = (_GANA[mi] != _GANA[fi] and "राक्षस" in {_GANA[mi], _GANA[fi]})
    gana_exception_reasons = []
    if gana_dosha_present:
        if mmoon == fmoon and not same_nakshatra:
            gana_exception_reasons.append("चंद्र राशि समान है, लेकिन नक्षत्र अलग हैं")
        if _lords_mutual_friends(ml, fl):
            gana_exception_reasons.append("दोनों चंद्र राशि स्वामी परस्पर मित्र हैं")
    gana_dosha = gana_dosha_present and not gana_exception_reasons

    items = [
        _koota("वर्ण / Varna", varna, 1, "वर का पारंपरिक वर्ण वर्ग वधू के समान या उससे ऊपर होने पर 1 अंक।"),
        _koota("वश्य / Vashya", vashya, 2, "पूरी राशि के वर्गों की तालिका; वधू की श्रेणी पंक्ति और वर की श्रेणी स्तंभ है।"),
        _koota("तारा / Tara", tara, 3, "वधू से वर और वर से वधू तक नवतारा गणना; 3, 5 और 7 शेष अशुभ माने गए।"),
        _koota("योनि / Yoni", yoni, 4, f"14 पशु-वर्गों की 14×14 तालिका; वधू {bride_yoni}, वर {groom_yoni}।"),
        _koota("गण / Gana", gana, 6, f"वधू {_GANA[fi]} गण और वर {_GANA[mi]} गण; दिशा-आधारित तालिका।"),
        _koota("मैत्री / Graha Maitri", maitri, 5, f"वर के राशि स्वामी {ml} का दृष्टिकोण: {groom_to_bride}; वधू के राशि स्वामी {fl} का दृष्टिकोण: {bride_to_groom}।"),
        _koota("भकूट / Bhakoot", bhakoot, 7, "2/12, 5/9 और 6/8 संबंधों की जाँच; दोष-भंग अलग दिखाया गया है।"),
        _koota("नाड़ी / Nadi", 0.0 if nadi_same else 8.0, 8, "आदि, मध्य और अंत्य नाड़ी; पारंपरिक अपवाद अलग जाँचे गए हैं।"),
    ]
    koota_rules = {
        "वर्ण / Varna": ("वर का वर्ण वर्ग वधू के समान या उससे ऊपर: 1/1; अन्यथा 0/1।", "दिशात्मक वर→वधू वर्ण तुलना; कोई अतिरिक्त अपवाद लागू नहीं किया गया।"),
        "वश्य / Vashya": ("वधू की वश्य श्रेणी पंक्ति और वर की श्रेणी स्तंभ वाली घोषित राशि-वर्ग तालिका।", "इस तालिका में अलग दोष-भंग लागू नहीं; score matrix से सीधे आता है।"),
        "तारा / Tara": ("दोनों दिशाओं में जन्म नक्षत्र से नवतारा गणना; शेष 3, 5, 7 अशुभ; प्रत्येक दिशा 1.5 अंक।", "दोनों दिशाओं के अंक अलग जोड़े गए; अतिरिक्त अपवाद लागू नहीं।"),
        "योनि / Yoni": ("14 पशु-वर्गों की 14×14 अनुकूलता तालिका; वधू पंक्ति और वर स्तंभ।", "तालिका के मैत्री/सम/शत्रु अंक ही लागू; अलग दोष-भंग नहीं।"),
        "गण / Gana": ("27 नक्षत्रों के देव/मनुष्य/राक्षस वर्गों की दिशात्मक score matrix।", "समान चंद्र राशि पर अलग नक्षत्र या परस्पर मित्र राशि-स्वामी के घोषित अपवाद जाँचे गए।"),
        "मैत्री / Graha Maitri": ("दोनों चंद्र राशियों के स्वामियों की पारस्परिक नैसर्गिक मित्रता; दोनों दिशाओं के संबंध से 0–5 अंक।", "एक ही स्वामी को 5 अंक; अन्यथा दोनों दिशाओं की मित्रता-सारणी।"),
        "भकूट / Bhakoot": ("चंद्र राशियों के 2/12, 5/9, 6/8 संबंध दोष-सूचक; अन्य संबंध 7/7।", "नाड़ी समान न होने पर समान स्वामी, परस्पर मित्र स्वामी, पूर्ण तारा और चयनित वश्य अपवाद जाँचे गए।"),
        "नाड़ी / Nadi": ("27 नक्षत्रों के आदि/मध्य/अंत्य वर्ग; समान नाड़ी पर मूल अंक 0/8, अलग नाड़ी पर 8/8।", "समान चंद्र राशि पर अलग नक्षत्र, समान नक्षत्र पर अलग चरण, अथवा समान नक्षत्र पर अलग चंद्र राशि के घोषित अपवाद जाँचे गए।"),
    }
    for item in items:
        rule, exception_check = koota_rules[item["name"]]
        item["rule"] = rule
        item["exception_check"] = exception_check
        item["d9_note"] = "D9 केवल सहायक cross-check है; इस कूट के मूल अंक/अपवाद नहीं बदलता।"
    # One canonical score/dosha state is returned for every consumer (UI, PDF, tests).
    total = round(sum(x["score"] for x in items), 1)
    maximum = round(sum(x["maximum"] for x in items), 1)
    score_state = {
        "total": total,
        "maximum": maximum,
        "koot_scores": {item["name"]: {"score": item["score"], "maximum": item["maximum"]}
                        for item in items},
        "nadi": {
            "score": 0.0 if nadi_same else 8.0, "maximum": 8.0,
            "same_nadi": nadi_same, "dosha_present": nadi_same,
            "dosha_active": nadi_dosha,
            "exception_applied": bool(nadi_exception_reasons),
            "exception_reasons": list(nadi_exception_reasons),
        },
        "bhakoot": {
            "score": 0.0 if bhakoot_dosha_present else 7.0, "maximum": 7.0,
            "dosha_present": bhakoot_dosha_present,
            "dosha_active": bhakoot_dosha,
            "exception_applied": bool(bhakoot_exception_reasons),
            "exception_reasons": list(bhakoot_exception_reasons),
        },
    }
    if maximum != 36 or total != round(sum(v["score"] for v in score_state["koot_scores"].values()), 1):
        raise ValueError("अष्टकूट अंक-सारांश में आंतरिक असंगति मिली।")
    dosha_findings = []
    if yoni == 0:
        dosha_findings.append({"name":"योनि दोष का पारंपरिक संकेत",
            "reason":f"वधू की योनि {bride_yoni} और वर की योनि {groom_yoni} इस तालिका में शत्रु-जोड़ी हैं।",
            "remedy":"इसे रिश्ते के बारे में निश्चित निष्कर्ष न मानें; अलग-अलग परंपराओं में तालिकाएँ बदल सकती हैं。",
            "remedy_levels":remedy_levels_for("yoni")})
    if nadi_dosha:
        dosha_findings.append({"name":"नाड़ी दोष का पारंपरिक संकेत",
            "reason":"दोनों नक्षत्र एक ही नाड़ी वर्ग में हैं और इस पद्धति का कोई लागू अपवाद नहीं मिला।",
            "remedy":"पूरी कुंडली की समीक्षा के बिना निष्कर्ष न निकालें।",
            "remedy_levels":remedy_levels_for("nadi")})
    if bhakoot_dosha:
        dosha_findings.append({"name":"भकूट दोष का पारंपरिक संकेत",
            "reason":"चंद्र राशियों का संबंध 2/12, 5/9 या 6/8 वर्ग में है और जाँचे गए दोष-भंग नियम लागू नहीं हुए।",
            "remedy":"यह केवल पारंपरिक संकेत है, रिश्ते के परिणाम का फैसला नहीं।",
            "remedy_levels":remedy_levels_for("bhakoot")})
    if gana_dosha:
        dosha_findings.append({"name":"गण दोष का पारंपरिक संकेत",
            "reason":"एक नक्षत्र राक्षस गण और दूसरा गैर-राक्षस गण में है; जाँचे गए अपवाद लागू नहीं हुए।",
            "remedy":"गण नाम किसी व्यक्ति के चरित्र या मूल्य का वर्णन नहीं करते।",
            "remedy_levels":remedy_levels_for("gana")})

    return {
        "total":total, "maximum":maximum, "kootas":items, "score_state":score_state, "dosha_findings":dosha_findings,
        "interpretation":"यह Muhurta Chintamani / Maniprabha पर आधारित एक घोषित अष्टकूट परंपरा का स्कोर है। अन्य पंचांगों और ग्रंथ-परंपराओं में कुछ तालिकाएँ तथा दोष-भंग नियम अलग हो सकते हैं। कुल अंक किसी रिश्ते की सफलता या असफलता का निश्चित निर्णय नहीं हैं।",
        "method":"Muhurta Chintamani / Maniprabha Ashta Koota; Lahiri sidereal Moon positions; groom=male input, bride=female input; whole-sign Vashya classes.",
        "rule_set":"Muhurta Chintamani / Maniprabha Ashta Koota + Lahiri ayanamsha",
        "nadi_score":0.0 if nadi_same else 8.0,
        "bhakoot_score":bhakoot,
        "d9_policy":"D9 is a separate qualitative cross-check and never modifies the 36-point Ashta Koota score.",
        "moon_signs":{"male":SIGNS[mmoon],"female":SIGNS[fmoon]},
        "nakshatras":{"male":male["moon_nakshatra"]["name"],"female":female["moon_nakshatra"]["name"]},
        "yoni_animals":{"male":groom_yoni,"female":bride_yoni},
        "nadi_dosha":nadi_dosha, "nadi_dosha_present":nadi_same,
        "nadi_dosha_cancelled":nadi_same and bool(nadi_exception_reasons),
        "nadi_exception_reasons":nadi_exception_reasons,
        "bhakoot_dosha":bhakoot_dosha, "bhakoot_dosha_present":bhakoot_dosha_present,
        "bhakoot_dosha_cancelled":bhakoot_dosha_present and bool(bhakoot_exception_reasons),
        "bhakoot_exception_reasons":bhakoot_exception_reasons,
        "gana_dosha":gana_dosha, "gana_dosha_present":gana_dosha_present,
        "gana_dosha_cancelled":gana_dosha_present and bool(gana_exception_reasons),
        "gana_exception_reasons":gana_exception_reasons,
        "tara_directional_scores":{"bride_to_groom":tara_forward,"groom_to_bride":tara_reverse},
        "graha_maitri_relations":{"groom_to_bride":groom_to_bride,"bride_to_groom":bride_to_groom},
    }

@app.post("/api/kundli-match")
def kundli_match(payload: KundliMatchRequest) -> dict[str, Any]:
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    if not _adult_on(payload.male.birth_date, today) or not _adult_on(payload.female.birth_date, today):
        raise HTTPException(status_code=422, detail="यह मिलान केवल 18 वर्ष या उससे अधिक आयु के वयस्कों के लिए उपलब्ध है।")
    male_chart = create_kundli(payload.male)
    female_chart = create_kundli(payload.female)
    matching = ashtakoota_match(male_chart, female_chart)
    male_d9, female_d9 = male_chart["navamsa"], female_chart["navamsa"]

    def d9_summary(chart: dict[str, Any]) -> dict[str, Any]:
        d9 = chart["navamsa"]
        seventh_sign_index = (d9["ascendant"]["sign_index"] + 6) % 12
        seventh_lord = _SIGN_LORD[seventh_sign_index]
        return {
            "navamsa_lagna": d9["ascendant"]["sign"],
            "moon_sign": d9["moon_sign"],
            "seventh_house_sign": SIGNS[seventh_sign_index],
            "seventh_house_lord": seventh_lord,
            "seventh_house_planets": d9["seventh_house"]["planets"],
            "mars_sign": d9["mars"]["sign"],
            "mars_house": d9["mars"]["house"],
            "venus_sign": d9["venus"]["sign"],
            "jupiter_sign": d9["jupiter"]["sign"],
        }

    male_manglik = male_chart["manglik"]["traditional_indicator"]
    female_manglik = female_chart["manglik"]["traditional_indicator"]
    male_d9_manglik = male_chart["dosha_assessment"]["navamsa_review"]["manglik_indicator_in_d9"]
    female_d9_manglik = female_chart["dosha_assessment"]["navamsa_review"]["manglik_indicator_in_d9"]
    return {
        "male": male_chart,
        "female": female_chart,
        "matching": matching,
        "navamsa_comparison": {
            "male": d9_summary(male_chart),
            "female": d9_summary(female_chart),
            "same_d9_moon_sign": male_d9["moon_sign"] == female_d9["moon_sign"],
            "same_d9_seventh_house_sign": (
                d9_summary(male_chart)["seventh_house_sign"]
                == d9_summary(female_chart)["seventh_house_sign"]
            ),
            "note": "D9 की यह तुलना सहायक पारंपरिक समीक्षा है; इसे 36 गुणों में अंक नहीं जोड़े जाते और यह रिश्ते का निश्चित निर्णय नहीं है।"
        },
        "manglik_comparison": {
            "male": male_chart["manglik"],
            "female": female_chart["manglik"],
            "both_have_traditional_indicator": male_manglik and female_manglik,
            "either_has_traditional_indicator": male_manglik or female_manglik,
            "both_have_d9_indicator": bool(male_d9_manglik and female_d9_manglik),
            "one_sided_d1_indicator": male_manglik != female_manglik,
            "balanced_d1_manglik_is_only_a_candidate": bool(male_manglik and female_manglik),
            "note": "D1 मंगल संकेत की दोनों ओर उपस्थिति को कुछ परंपराएँ संतुलन मानती हैं; यह स्वतः दोष-भंग नहीं। D9 सहायक cross-check है। नियम और अपवाद परंपरा के अनुसार बदलते हैं।"
        },
        "method": "Lahiri sidereal / Swiss Ephemeris; whole-sign D1 and D9 houses; traditional approximate Ashtakoota"
    }


HOUSE_THEMES = {
    1: ("आत्मविश्वास और पहल", "आज अपनी प्राथमिकताओं को स्पष्ट रखें और छोटे काम पहले पूरे करें।"),
    2: ("परिवार और आर्थिक अनुशासन", "खर्च सोच-समझकर करें और परिवार से बातचीत में धैर्य रखें।"),
    3: ("संवाद और प्रयास", "सीखने, लिखने और जरूरी बातचीत के लिए समय निकालें।"),
    4: ("घर और मन की शांति", "घर के काम व्यवस्थित करें और आराम के लिए समय रखें।"),
    5: ("रचनात्मकता और सीखना", "नई चीज सीखने या रचनात्मक काम पर ध्यान दें।"),
    6: ("दिनचर्या और जिम्मेदारियाँ", "कामों की सूची बनाएं और नियमित दिनचर्या बनाए रखें।"),
    7: ("साझेदारी और रिश्ते", "दूसरों की बात ध्यान से सुनें और मिलकर निर्णय लें।"),
    8: ("धैर्य और बदलाव", "जल्दबाजी से बचें; अधूरे कामों की समीक्षा करें।"),
    9: ("ज्ञान और नए विचार", "पढ़ाई, योजना और अनुभवी लोगों से सलाह पर ध्यान दें।"),
    10: ("काम और लक्ष्य", "जिम्मेदारियों को प्राथमिकता दें और एक जरूरी लक्ष्य पूरा करें।"),
    11: ("मित्र और योजनाएँ", "सहयोगियों से संपर्क करें और लंबी अवधि की योजना बनाएं।"),
    12: ("आराम और आत्मचिंतन", "अनावश्यक व्यस्तता कम रखें और अगले दिन की तैयारी करें।"),
}
# Traditional Parashari graha drishti: all planets aspect the 7th;
# Mars additionally 4th/8th, Jupiter 5th/9th, Saturn 3rd/10th.
GRAHA_ASPECTS = {
    "मंगल": (4, 7, 8),
    "गुरु": (5, 7, 9),
    "शनि": (3, 7, 10),
}
PLANET_NATURE = {
    "सूर्य": "क्रियाशीलता और जिम्मेदारी", "चंद्र": "मन और भावनाएँ",
    "मंगल": "साहस और ऊर्जा", "बुध": "बातचीत और बुद्धि",
    "गुरु": "ज्ञान और विस्तार", "शुक्र": "संबंध और सुविधा",
    "शनि": "अनुशासन और धैर्य", "राहु": "नई चाह और असामान्य दिशा",
    "केतु": "अंतर्मंथन और विरक्ति",
}
HOUSE_ADVICE = {
    1: "अपनी ऊर्जा को स्पष्ट लक्ष्य और संतुलित दिनचर्या में लगाएँ।",
    2: "बातचीत और खर्च में संयम रखें; जरूरी बातों को प्राथमिकता दें।",
    3: "सीखने, संवाद और छोटे प्रयासों को आगे बढ़ाने का अच्छा अवसर मानें।",
    4: "घर, आराम और मन की शांति से जुड़े कामों को समय दें।",
    5: "रचनात्मक काम और अध्ययन में धैर्यपूर्वक प्रगति करें।",
    6: "काम, जिम्मेदारियों और स्वास्थ्यकर दिनचर्या को व्यवस्थित रखें।",
    7: "साझेदारी में स्पष्ट संवाद और आपसी सम्मान बनाए रखें।",
    8: "बदलाव या अनिश्चितता में जल्दबाजी के बजाय तथ्यों पर ध्यान दें।",
    9: "ज्ञान, प्रशिक्षण और दूरगामी योजनाओं पर ध्यान देना उपयोगी रहेगा।",
    10: "काम की प्राथमिकताएँ तय करें और जिम्मेदारियों को व्यवस्थित करें।",
    11: "मित्रों, समूहों और दीर्घकालीन योजनाओं से जुड़े काम आगे बढ़ाएँ।",
    12: "आराम, आत्मचिंतन और अधूरे काम समेटने के लिए समय रखें।",
}

DAILY_GUIDANCE_RULES = {
    "love": {
        "title": "❤️ प्रेम और रिश्ते",
        "houses": [5, 7, 11, 12, 2],
        "planets": ["शुक्र", "चंद्र", "गुरु", "मंगल", "शनि"],
        "house_text": {
            5: "अपनों के साथ समय बिताएँ और अपनी भावनाएँ सहजता से व्यक्त करें।",
            7: "दूसरे व्यक्ति की बात ध्यान से सुनें और मतभेद को शांत बातचीत से सुलझाएँ।",
            11: "मित्रों और परिचितों से मेलजोल बढ़ाएँ; नए संबंधों में धीरे-धीरे आगे बढ़ें।",
            12: "निजता और व्यक्तिगत सीमाओं का सम्मान करें। किसी बात पर तुरंत प्रतिक्रिया देने से बचें।",
            2: "परिवार या प्रियजन से बातचीत में संयम रखें और छोटी बातों को अनावश्यक रूप से न बढ़ाएँ।",
        },
    },
    "career": {
        "title": "💼 नौकरी और कार्यक्षेत्र",
        "houses": [10, 6, 3, 9, 11, 2],
        "planets": ["सूर्य", "शनि", "बुध", "गुरु", "मंगल"],
        "house_text": {
            10: "काम की जिम्मेदारियों को प्राथमिकता दें और सबसे जरूरी काम पहले पूरा करें।",
            6: "दैनिक कामकाज व्यवस्थित रखें और सहकर्मियों के साथ तालमेल बनाए रखें।",
            3: "लिखने, बातचीत करने और नया कौशल सीखने से काम में प्रगति हो सकती है।",
            9: "प्रशिक्षण लें या अनुभवी व्यक्ति से सलाह लेकर आगे की दिशा तय करें।",
            11: "सहकर्मियों और कामकाजी परिचितों से उपयोगी विचार साझा करें।",
            2: "काम से जुड़ी शर्तें, जरूरी दस्तावेज और अपनी बात स्पष्ट रखें।",
        },
    },
    "business": {
        "title": "🏪 व्यापार और कारोबार",
        "houses": [7, 10, 2, 11, 3, 6],
        "planets": ["बुध", "गुरु", "शनि", "मंगल", "शुक्र"],
        "house_text": {
            7: "ग्राहकों और साझेदारों से स्पष्ट बातचीत करें। किसी समझौते से पहले उसकी शर्तें ध्यान से पढ़ें।",
            10: "काम की योजना, सामान की गुणवत्ता और समय पर आपूर्ति पर ध्यान दें।",
            2: "मूल्य, भुगतान और रोज़ की आमदनी-खर्च का हिसाब जाँचें।",
            11: "पुराने ग्राहकों से संपर्क बनाए रखें और नए ग्राहकों तक पहुँचने की योजना बनाएँ।",
            3: "प्रचार, फोन और ग्राहकों से दोबारा संपर्क करने जैसे छोटे काम पूरे करें।",
            6: "माल की उपलब्धता, कर्मचारियों और रोज़मर्रा के संचालन की समीक्षा करें।",
        },
    },
    "money": {
        "title": "💰 धन और खर्च",
        "houses": [2, 11, 8, 12, 5],
        "planets": ["गुरु", "शुक्र", "बुध", "शनि", "मंगल"],
        "house_text": {
            2: "आमदनी और खर्च का हिसाब देखें तथा जरूरी भुगतान को प्राथमिकता दें।",
            11: "मिलने वाली रकम और बाकी भुगतानों का लेखा अद्यतन रखें।",
            8: "साझा धन, उधार, कर या आर्थिक दस्तावेजों की जाँच सावधानी से करें।",
            12: "अनावश्यक खरीदारी टालें और छोटे-छोटे खर्चों पर ध्यान दें।",
            5: "बड़ा आर्थिक जोखिम लेने से पहले पूरी जानकारी और अपनी आर्थिक सीमा समझ लें।",
        },
    },
    "family": {
        "title": "🏡 परिवार और घर",
        "houses": [4, 2, 9, 7, 12],
        "planets": ["चंद्र", "शुक्र", "गुरु", "शनि", "सूर्य"],
        "house_text": {
            4: "घर के जरूरी काम पूरे करें और परिवार के साथ सुकून के कुछ पल बिताएँ।",
            2: "घर के खर्चों और पारिवारिक बातचीत में धैर्य तथा साफगोई रखें।",
            9: "बुजुर्गों के अनुभव सुनें और परिवार की योजनाओं पर मिलकर विचार करें।",
            7: "घर के फैसलों में सभी की राय लें और हर सदस्य की जरूरत समझें।",
            12: "व्यस्त दिनचर्या के बीच परिवार के साथ-साथ अपने विश्राम के लिए भी समय निकालें।",
        },
    },
    "wellbeing": {
        "title": "🌿 स्वास्थ्य और दिनचर्या",
        "houses": [1, 6, 12, 8, 3],
        "planets": ["चंद्र", "सूर्य", "शनि", "मंगल", "शुक्र"],
        "house_text": {
            1: "दिन की शुरुआत सोच-समझकर करें और काम अपनी क्षमता के अनुसार बाँटें।",
            6: "भोजन, पानी, नींद और रोज़मर्रा की दिनचर्या में नियमितता रखें।",
            12: "पर्याप्त आराम और नींद के लिए समय निकालें; थकान होने पर काम का बोझ घटाएँ।",
            8: "थकावट महसूस हो तो थोड़ा विराम लें और जरूरी काम धीरे-धीरे करें।",
            3: "लंबे समय तक एक ही जगह बैठने के बजाय बीच-बीच में उठकर थोड़ा चलें-फिरें।",
        },
    },
}
PLANET_PLAIN_ADVICE = {
    "सूर्य": "अपनी जिम्मेदारी निभाएँ और अपनी बात स्पष्ट रखें।",
    "चंद्र": "भावनाओं में बहकर तुरंत जवाब देने के बजाय कुछ पल ठहरें।",
    "मंगल": "जल्दबाजी और कठोर शब्दों से बचें; अपनी सक्रियता को सही काम में लगाएँ।",
    "बुध": "बातचीत, लिखित संदेश और दस्तावेज़ ध्यान से जाँचें।",
    "गुरु": "आवश्यकता हो तो अनुभवी व्यक्ति की राय लें।",
    "शुक्र": "विनम्रता, सहयोग और आपसी सम्मान बनाए रखें।",
    "शनि": "धैर्य और नियमितता के साथ आगे बढ़ें।",
    "राहु": "नई जानकारी की पुष्टि करें; जाँचे बिना उस पर भरोसा न करें।",
    "केतु": "अनावश्यक उलझनों से हटकर जरूरी बात पर ध्यान दें।",
}

def build_daily_category_guidance(planet_houses: dict[str, int],
                                  aspects: dict[str, list[str]]) -> dict[str, dict[str, Any]]:
    """Create plain-language daily topics from each sign's transit houses and aspects."""
    guidance: dict[str, dict[str, Any]] = {}
    for key, rule in DAILY_GUIDANCE_RULES.items():
        ranked = []
        for order, house in enumerate(rule["houses"]):
            occupants = [planet for planet, placed_house in planet_houses.items()
                         if placed_house == house]
            aspectors = aspects.get(str(house), [])
            score = len(occupants) * 3 + len(aspectors)
            if house == planet_houses.get("चंद्र"):
                score += 1
            relevant = [p for p in rule["planets"] if p in occupants + aspectors]
            ranked.append((score, len(relevant), -order, house, occupants, aspectors, relevant))
        _, _, _, house, occupants, aspectors, relevant = max(ranked, key=lambda item: item[:3])
        influencers = occupants + [p for p in aspectors if p not in occupants]
        lead_planet = next((p for p in rule["planets"] if p in influencers), None)
        text_parts = [rule["house_text"][house]]
        if lead_planet:
            text_parts.append(PLANET_PLAIN_ADVICE[lead_planet])
        # Keep each sentence only once if the planet advice repeats the category text.
        unique_sentences = list(dict.fromkeys(
            sentence.strip() for part in text_parts
            for sentence in part.split("।") if sentence.strip()
        ))
        text = "। ".join(unique_sentences) + "।"
        guidance[key] = {
            "title": rule["title"],
            "text": text,
            "base_text": rule["house_text"][house],
            "planet_advice": PLANET_PLAIN_ADVICE.get(lead_planet, ""),
            "house": house,
            "influencing_planets": influencers,
        }
    return guidance

def daily_house_aspects(transits: list[dict[str, Any]], sign_index: int) -> dict[str, list[str]]:
    """Return traditional aspecting planets for each house from a sign-based chart."""
    result = {str(house): [] for house in range(1, 13)}
    for planet in transits:
        source_house = ((planet["sign_index"] - sign_index) % 12) + 1
        offsets = GRAHA_ASPECTS.get(planet["name"], (7,))
        for offset in offsets:
            target_house = ((source_house + offset - 2) % 12) + 1
            result[str(target_house)].append(planet["name"])
    return result


def build_daily_caution(planet_houses: dict[str, int],
                        aspects: dict[str, list[str]]) -> dict[str, str]:
    """Give a mild transit-based caution, never label a daily transit as a birth dosha."""
    challenging_houses = {8, 12}
    candidates = []
    for planet in ("मंगल", "शनि", "राहु", "केतु"):
        house = planet_houses.get(planet)
        affected = house in challenging_houses or any(
            planet in aspects.get(str(target), []) for target in challenging_houses
        )
        if affected:
            candidates.append(planet)
    remedies = {
        "मंगल": "आज जल्दबाजी और तीखी प्रतिक्रिया से बचें; काम सोचकर करें। चाहें तो मंगलवार को हनुमान जी का स्मरण करें।",
        "शनि": "काम को छोटे हिस्सों में बाँटें, धैर्य रखें और जरूरतमंद की व्यावहारिक मदद करें।",
        "राहु": "अफवाह या अधूरी जानकारी पर फैसला न लें; तथ्य दोबारा जाँचें।",
        "केतु": "ध्यान भटकने पर जरूरी कामों की छोटी सूची बनाएँ और शांत मन से आगे बढ़ें।",
    }
    if candidates:
        lead = candidates[0]
        return {
            "title": "आज की सावधानी (गोचर संकेत)",
            "message": "आज " + " और ".join(candidates) + " के गोचर-संबंधी संकेतों के कारण धैर्य और जाँच-पड़ताल पर ध्यान दें। यह जन्मकुंडली का दोष नहीं है।",
            "remedy": remedies[lead],
            "remedy_levels": remedy_levels_for("daily"),
            "basis": "आज के गोचर में 8वें/12वें भाव की पारंपरिक स्थिति या दृष्टि।",
        }
    return {
        "title": "आज की सावधानी और सरल उपाय",
        "message": "आज कोई प्रमुख चुनौतीपूर्ण 8वें/12वें भाव का गोचर-संकेत इस सरल जाँच में नहीं मिला।",
        "remedy": "अपने जरूरी काम व्यवस्थित रखें, विनम्रता से बात करें और अपनी परिस्थिति के अनुसार निर्णय लें।",
        "remedy_levels": remedy_levels_for("daily"),
        "basis": "आज के गोचर की सीमित पारंपरिक जाँच; यह सभी योगों/दोषों की जाँच नहीं है।",
    }



def build_daily_transit_doshas(longitudes: dict[str, float]) -> dict[str, Any]:
    """Screen a small set of transit conjunction indicators; not a birth-chart dosha verdict."""
    pairs = [
        ("ग्रहण योग का गोचर-संकेत", "सूर्य", "राहु", "grahan"),
        ("ग्रहण योग का गोचर-संकेत", "चंद्र", "राहु", "grahan"),
        ("ग्रहण योग का गोचर-संकेत", "सूर्य", "केतु", "grahan"),
        ("ग्रहण योग का गोचर-संकेत", "चंद्र", "केतु", "grahan"),
        ("गुरु-चांडाल का गोचर-संकेत", "गुरु", "राहु", "guru_chandal"),
        ("गुरु-केतु युति का गोचर-संकेत", "गुरु", "केतु", "guru_ketu"),
        ("श्रापित योग का गोचर-संकेत", "शनि", "राहु", "shrapit"),
        ("अंगारक योग का गोचर-संकेत", "मंगल", "राहु", "angarak"),
    ]
    found = []
    seen = set()
    for title, first, second, key in pairs:
        gap = _angle_distance(longitudes[first], longitudes[second])
        threshold = 12 if key == "grahan" else 8
        if gap <= threshold and (title, first, second) not in seen:
            seen.add((title, first, second))
            found.append({
                "name": title,
                "reason": f"{first} और {second} के बीच लगभग {gap:.1f}° का गोचर-अंतर (सरल {threshold}° सीमा)।",
                "remedy_levels": remedy_levels_for(key),
                "note": "यह आज का गोचर-संकेत है, आपकी जन्मकुंडली का स्थायी दोष नहीं।",
            })
    return {
        "items": found,
        "checked": ["ग्रहण", "गुरु-चांडाल", "गुरु-केतु", "श्रापित", "अंगारक"],
        "note": "गोचर-युति की सीमित जाँच; यह सभी दैनिक योगों या व्यक्तिगत दशा का विश्लेषण नहीं है।",
    }


def build_daily_interpretation(sign: str, planet_houses: dict[str, int],
                               aspects: dict[str, list[str]],
                               transit_longitudes: dict[str, float] | None = None) -> dict[str, Any]:
    """Create a restrained, transparent traditional-astrology summary from transit houses."""
    themes = []
    for planet, house in planet_houses.items():
        themes.append({
            "planet": planet,
            "house": house,
            "theme": PLANET_NATURE[planet],
            "meaning": HOUSE_THEMES[house][0],
        })
    priority = [
        ("काम और जिम्मेदारियाँ", (10, 6), "सूर्य", "काम की प्राथमिकताएँ तय करें और जिम्मेदारियों को व्यवस्थित रखें।"),
        ("धन और परिवार", (2, 11), "गुरु", "आर्थिक फैसलों में जानकारी जाँचें और परिवार से स्पष्ट संवाद रखें।"),
        ("संबंध और सहयोग", (7, 5), "शुक्र", "साझेदारी में सम्मान, स्पष्टता और धैर्य रखें।"),
        ("सीखना और संवाद", (3, 9), "बुध", "सीखने और जरूरी बातचीत के लिए समय निकालें।"),
        ("दिनचर्या और धैर्य", (6, 12), "शनि", "काम और आराम के बीच संतुलन रखें; एक समय में एक काम करें।"),
    ]
    focus = []
    for label, houses, planet, advice in priority:
        if planet_houses.get(planet) in houses or any(
            planet in aspects.get(str(house), []) for house in houses
        ):
            focus.append({"area": label, "advice": advice})
    if not focus:
        focus.append({"area": "संतुलन और योजना", "advice": HOUSE_ADVICE[planet_houses["चंद्र"]]})
    moon_house = planet_houses["चंद्र"]
    return {
        "theme": HOUSE_THEMES[moon_house][0],
        "forecast": HOUSE_ADVICE[moon_house],
        "focus": focus[:3],
        "guidance": build_daily_category_guidance(planet_houses, aspects),
        "daily_caution": build_daily_caution(planet_houses, aspects),
        "transit_doshas": build_daily_transit_doshas(transit_longitudes) if transit_longitudes else {"items": [], "checked": [], "note": "गोचर-ग्रहों की डिग्री उपलब्ध नहीं।"},
        "planet_houses": planet_houses,
        "aspects": aspects,
        "planetary_summary": themes,
    }

WEEKDAYS_HI = ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"]
def build_daily_rashifal_for_date(today: date,
                                  timezone_name: str = "Asia/Kolkata") -> dict[str, Any]:
    """Build all twelve sign reports from local noon in the requested IANA timezone."""
    local_noon = datetime.combine(today, time(12, 0), ZoneInfo(timezone_name))
    utc_noon = local_noon.astimezone(timezone.utc)
    utc_hour = (utc_noon.hour + utc_noon.minute / 60.0
                + utc_noon.second / 3600.0 + utc_noon.microsecond / 3_600_000_000.0)
    jd = swe.julday(utc_noon.year, utc_noon.month, utc_noon.day, utc_hour, swe.GREG_CAL)
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    tropical_flags = swe.FLG_SWIEPH | swe.FLG_SPEED
    # The basic API omits nutation; use the extended API with matching flags
    # so tropical-minus-ayanamsha agrees with Swiss Ephemeris sidereal output.
    _, ayanamsha = swe.get_ayanamsa_ex_ut(jd, tropical_flags)
    transit_specs = [
        ("सूर्य", swe.SUN), ("चंद्र", swe.MOON), ("मंगल", swe.MARS),
        ("बुध", swe.MERCURY), ("गुरु", swe.JUPITER), ("शुक्र", swe.VENUS),
        ("शनि", swe.SATURN), ("राहु", swe.MEAN_NODE)
    ]
    transit_longitudes: dict[str, float] = {}
    transits: list[dict[str, Any]] = []
    verification_differences: list[float] = []
    for name, planet_id in transit_specs:
        # Primary path: Swiss Ephemeris sidereal calculation with Lahiri mode.
        values, _ = swe.calc_ut(jd, planet_id, FLAGS)
        longitude = norm(values[0])
        # Cross-check path: tropical longitude minus extended Lahiri ayanamsha,
        # with matching flags and nutation treatment.
        tropical_values, _ = swe.calc_ut(jd, planet_id, tropical_flags)
        crosscheck_longitude = norm(tropical_values[0] - ayanamsha)
        difference = abs((longitude - crosscheck_longitude + 180.0) % 360.0 - 180.0)
        difference_arcsec = difference * 3600.0
        verification_differences.append(difference_arcsec)
        transit_longitudes[name] = longitude
        transits.append({
            "name": name,
            **sign_info(longitude),
            "nakshatra": nakshatra_info(longitude),
            "retrograde": values[3] < 0,
            "verification": {
                "method": "Swiss Ephemeris tropical longitude − extended Lahiri ayanamsha",
                "longitude": round(crosscheck_longitude, 8),
                "difference_arcseconds": round(difference_arcsec, 6),
                "matched": difference_arcsec < 1.0
            }
        })
    rahu_longitude = transit_longitudes["राहु"]
    ketu_longitude = norm(rahu_longitude + 180.0)
    transit_longitudes["केतु"] = ketu_longitude
    ketu_crosscheck = norm(transits[-1]["verification"]["longitude"] + 180.0)
    ketu_difference = abs((ketu_longitude - ketu_crosscheck + 180.0) % 360.0 - 180.0) * 3600.0
    verification_differences.append(ketu_difference)
    transits.append({
        "name": "केतु", **sign_info(ketu_longitude),
        "nakshatra": nakshatra_info(ketu_longitude), "retrograde": True,
        "verification": {
            "method": "Rahu antipode (180°)",
            "longitude": round(ketu_crosscheck, 8),
            "difference_arcseconds": round(ketu_difference, 6),
            "matched": ketu_difference < 1.0
        }
    })

    moon_longitude = transit_longitudes["चंद्र"]
    tithi_result = calculate_tithi(transit_longitudes["सूर्य"], moon_longitude)
    paksha = tithi_result["paksha"]
    moon_sign = int(moon_longitude // 30)
    sun_sign = int(transit_longitudes["सूर्य"] // 30)

    items = []
    for index, sign in enumerate(SIGNS):
        moon_house = ((moon_sign - index) % 12) + 1
        sun_house = ((sun_sign - index) % 12) + 1
        theme, advice = HOUSE_THEMES[moon_house]
        sun_theme, _ = HOUSE_THEMES[sun_house]
        planet_houses = {
            planet["name"]: ((planet["sign_index"] - index) % 12) + 1
            for planet in transits
        }
        aspects = daily_house_aspects(transits, index)
        interpretation = build_daily_interpretation(sign, planet_houses, aspects, transit_longitudes)
        items.append({
            "sign": sign,
            **interpretation,
            "transit_moon_house": moon_house,
            "transit_sun_house": sun_house,
        })
    weekday_index = today.weekday()
    return {
        "date": today.isoformat(),
        "date_hi": today.strftime("%d/%m/%Y"),
        "weekday": WEEKDAYS_HI[weekday_index],
        "moon_sign": SIGNS[moon_sign],
        "sun_sign": SIGNS[sun_sign],
        "moon_nakshatra": nakshatra_info(moon_longitude),
        "tithi": tithi_result,
        "snapshot_time": f"12:00 {timezone_name}",
        "transits": transits,
        "verification": {
            "engine": "Swiss Ephemeris",
            "primary_method": "Sidereal calculation with Lahiri ayanamsha",
            "crosscheck_method": "Tropical calculation minus extended Lahiri ayanamsha with matching flags; Ketu checked as Rahu antipode",
            "all_planets_matched": all(p["verification"]["matched"] for p in transits),
            "maximum_difference_arcseconds": round(max(verification_differences, default=0.0), 6)
        },
        "rashifal": items,
        "calculation_note": "यह सामान्य दैनिक राशिफल चुने गए समय-क्षेत्र के स्थानीय 12:00 बजे के निरयन गोचर (लाहिड़ी अयनांश) और प्रत्येक राशि से ग्रहों के भाव-स्थान पर आधारित है। ग्रहों के अंशों का उसी Swiss Ephemeris के tropical longitude और matching flags वाले extended Lahiri ayanamsha से क्रॉस-चेक किया जाता है; यह अलग खगोलीय इंजन की पुष्टि नहीं है। यह पारंपरिक ज्योतिषीय व्याख्या है, वैज्ञानिक रूप से प्रमाणित भविष्यवाणी नहीं। व्यक्तिगत फल के लिए जन्मकुंडली, दशा और जन्मस्थान सहित विस्तृत गणना आवश्यक होती है।"
    }


CHOGHADIYA_NAMES = {"uday":"उद्वेग","amrit":"अमृत","rog":"रोग","labh":"लाभ","shubh":"शुभ","char":"चर","kaal":"काल"}
CHOGHADIYA_DAY = [
 ["uday","amrit","rog","labh","shubh","char","kaal"],
 ["char","kaal","uday","amrit","rog","labh","shubh"],
 ["labh","shubh","char","kaal","uday","amrit","rog"],
 ["amrit","rog","labh","shubh","char","kaal","uday"],
 ["kaal","uday","amrit","rog","labh","shubh","char"],
 ["shubh","char","kaal","uday","amrit","rog","labh"],
 ["rog","labh","shubh","char","kaal","uday","amrit"],
 ["uday","amrit","rog","labh","shubh","char","kaal"],
]
CHOGHADIYA_NIGHT = [
 ["shubh","char","kaal","uday","amrit","rog","labh"],
 ["amrit","rog","labh","shubh","char","kaal","uday"],
 ["char","kaal","uday","amrit","rog","labh","shubh"],
 ["rog","labh","shubh","char","kaal","uday","amrit"],
 ["kaal","uday","amrit","rog","labh","shubh","char"],
 ["labh","shubh","char","kaal","uday","amrit","rog"],
 ["uday","amrit","rog","labh","shubh","char","kaal"],
 ["shubh","char","kaal","uday","amrit","rog","labh"],
]

def _sun_event(jd_ut: float, latitude: float, longitude: float, event: int) -> float:
    result, times = swe.rise_trans(jd_ut, swe.SUN, event, (longitude, latitude, 0.0))
    if result != 0:
        raise ValueError("इस तारीख और लोकेशन के लिए सूर्योदय/सूर्यास्त नहीं मिल पाया।")
    return float(times[0])

def _local_julian_day(local_date: date, timezone_name: str) -> float:
    local_midnight = datetime.combine(local_date, time.min, ZoneInfo(timezone_name))
    utc_midnight = local_midnight.astimezone(timezone.utc)
    return swe.julday(utc_midnight.year, utc_midnight.month, utc_midnight.day,
                      utc_midnight.hour + utc_midnight.minute/60 + utc_midnight.second/3600,
                      swe.GREG_CAL)

def _jd_to_local(jd_value: float, timezone_name: str) -> datetime:
    utc_value = datetime.fromtimestamp((jd_value - 2440587.5) * 86400, tz=timezone.utc)
    return utc_value.astimezone(ZoneInfo(timezone_name))

def build_choghadiya(local_day: date, latitude: float, longitude: float) -> dict[str, Any]:
    timezone_name = resolve_timezone(latitude, longitude)
    if not timezone_name:
        raise ValueError("इस लोकेशन का समय क्षेत्र निर्धारित नहीं हो पाया।")
    day_start = _local_julian_day(local_day, timezone_name)
    sunrise_jd = _sun_event(day_start, latitude, longitude, swe.CALC_RISE)
    sunset_jd = _sun_event(sunrise_jd + 0.0001, latitude, longitude, swe.CALC_SET)
    next_day = local_day.fromordinal(local_day.toordinal() + 1)
    next_start = _local_julian_day(next_day, timezone_name)
    next_sunrise_jd = _sun_event(next_start, latitude, longitude, swe.CALC_RISE)
    sunrise, sunset, next_sunrise = (_jd_to_local(x, timezone_name) for x in (sunrise_jd, sunset_jd, next_sunrise_jd))
    # Supplied chart columns are Sunday through Saturday.
    weekday_sunday_zero = (local_day.weekday() + 1) % 7
    def periods(start: datetime, end: datetime, table: list[list[str]]) -> list[dict[str, Any]]:
        span = (end - start).total_seconds() / 8
        result = []
        for i, row in enumerate(table):
            begin = start + timedelta(seconds=span * i)
            finish = start + timedelta(seconds=span * (i + 1))
            result.append({"number": i+1, "name": CHOGHADIYA_NAMES[row[weekday_sunday_zero]],
                           "start": begin.isoformat(), "end": finish.isoformat(),
                           "time": begin.strftime("%I:%M %p") + " – " + finish.strftime("%I:%M %p")})
        return result
    return {"date": local_day.isoformat(), "weekday": WEEKDAYS_HI[local_day.weekday()],
            "timezone": timezone_name, "latitude": round(latitude,5), "longitude": round(longitude,5),
            "sunrise": sunrise.isoformat(), "sunset": sunset.isoformat(),
            "next_sunrise": next_sunrise.isoformat(),
            "day": periods(sunrise, sunset, CHOGHADIYA_DAY),
            "night": periods(sunset, next_sunrise, CHOGHADIYA_NIGHT),
            "note": "स्थानीय सूर्योदय से सूर्यास्त और सूर्यास्त से अगले सूर्योदय तक के समय को आठ बराबर भागों में बाँटा गया है। क्रम आपके भेजे हुए चौघड़िया चार्ट के अनुसार है।"}

PANCHANG_YOGA_NAMES = [
    "विष्कम्भ", "प्रीति", "आयुष्मान", "सौभाग्य", "शोभन", "अतिगण्ड",
    "सुकर्मा", "धृति", "शूल", "गण्ड", "वृद्धि", "ध्रुव", "व्याघात",
    "हर्षण", "वज्र", "सिद्धि", "व्यतीपात", "वरीयान", "परिघ", "शिव",
    "सिद्ध", "साध्य", "शुभ", "शुक्ल", "ब्रह्म", "इन्द्र", "वैधृति"
]
KARANA_MOVABLE_NAMES = [
    "बव", "बालव", "कौलव", "तैतिल", "गर", "वणिज", "विष्टि"
]
KARANA_FIXED_NAMES = ["शकुनि", "चतुष्पद", "नाग"]


def _panchang_angles(jd_ut: float) -> tuple[float, float, float]:
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    sun_values, _ = swe.calc_ut(jd_ut, swe.SUN, FLAGS)
    moon_values, _ = swe.calc_ut(jd_ut, swe.MOON, FLAGS)
    sun_longitude, moon_longitude = norm(sun_values[0]), norm(moon_values[0])
    return sun_longitude, moon_longitude, norm(moon_longitude - sun_longitude)


def _next_angle_boundary(jd_start: float, timezone_name: str,
                         angle_function: Any, step_degrees: float) -> str:
    """Find the next increasing angular boundary after local sunrise."""
    start_angle = angle_function(jd_start)
    remaining = step_degrees - (start_angle % step_degrees)
    if remaining < 1e-8:
        remaining = step_degrees

    previous_jd = jd_start
    upper_jd = None
    for interval in range(1, 193):  # up to 48 hours, sampled every 15 minutes
        candidate_jd = jd_start + interval / 96.0
        progress = (angle_function(candidate_jd) - start_angle) % 360.0
        if progress >= remaining:
            upper_jd = candidate_jd
            break
        previous_jd = candidate_jd
    if upper_jd is None:
        raise ValueError("पंचांग की अगली सीमा का समय निर्धारित नहीं हो पाया।")

    lower_jd = previous_jd
    for _ in range(42):
        middle_jd = (lower_jd + upper_jd) / 2.0
        progress = (angle_function(middle_jd) - start_angle) % 360.0
        if progress >= remaining:
            upper_jd = middle_jd
        else:
            lower_jd = middle_jd
    return _jd_to_local(upper_jd, timezone_name).isoformat()


def build_panchang(local_day: date, latitude: float, longitude: float) -> dict[str, Any]:
    """Build sunrise-based five-limb Panchang and local end times."""
    timezone_name = resolve_timezone(latitude, longitude)
    if not timezone_name:
        raise ValueError("इस लोकेशन का समय क्षेत्र निर्धारित नहीं हो पाया।")
    day_start = _local_julian_day(local_day, timezone_name)
    sunrise_jd = _sun_event(day_start, latitude, longitude, swe.CALC_RISE)
    sunset_jd = _sun_event(sunrise_jd + 0.0001, latitude, longitude, swe.CALC_SET)
    sunrise = _jd_to_local(sunrise_jd, timezone_name)
    sunset = _jd_to_local(sunset_jd, timezone_name)

    sun_longitude, moon_longitude, elongation = _panchang_angles(sunrise_jd)
    tithi_result = calculate_tithi(sun_longitude, moon_longitude)
    tithi_number = tithi_result["number"]
    tithi_lunar_number = tithi_result["lunar_day_number"]
    paksha = tithi_result["paksha"]
    nakshatra_number = min(27, int(moon_longitude / (360.0 / 27.0)) + 1)
    yoga_angle = norm(sun_longitude + moon_longitude)
    yoga_number = min(27, int(yoga_angle / (360.0 / 27.0)) + 1)
    karana_number = min(60, int(elongation // 6.0) + 1)
    if karana_number == 1:
        karana_name = "किंस्तुघ्न"
    elif karana_number <= 57:
        karana_name = KARANA_MOVABLE_NAMES[(karana_number - 2) % 7]
    else:
        karana_name = KARANA_FIXED_NAMES[karana_number - 58]

    def elongation_at(jd_value: float) -> float:
        return _panchang_angles(jd_value)[2]

    def moon_at(jd_value: float) -> float:
        return _panchang_angles(jd_value)[1]

    def yoga_at(jd_value: float) -> float:
        sun, moon, _ = _panchang_angles(jd_value)
        return norm(sun + moon)

    tithi_end = _next_angle_boundary(sunrise_jd, timezone_name, elongation_at, 12.0)
    nakshatra_end = _next_angle_boundary(
        sunrise_jd, timezone_name, moon_at, 360.0 / 27.0
    )
    moon_sign_end = _next_angle_boundary(
        sunrise_jd, timezone_name, moon_at, 30.0
    )
    yoga_end = _next_angle_boundary(
        sunrise_jd, timezone_name, yoga_at, 360.0 / 27.0
    )
    karana_end = _next_angle_boundary(sunrise_jd, timezone_name, elongation_at, 6.0)
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    ayanamsha_flags, ayanamsha = swe.get_ayanamsa_ex_ut(
        sunrise_jd, swe.FLG_SWIEPH | swe.FLG_SPEED
    )
    return {
        "date": local_day.isoformat(),
        "weekday": WEEKDAYS_HI[local_day.weekday()],
        "timezone": timezone_name,
        "coordinates": {"latitude": round(latitude, 6), "longitude": round(longitude, 6)},
        "sunrise": sunrise.isoformat(),
        "sunset": sunset.isoformat(),
        "calculated_at": "स्थानीय सूर्योदय",
        "tithi": {
            **tithi_result,
            "ends_at": tithi_end,
        },
        "nakshatra": {
            **nakshatra_info(moon_longitude), "ends_at": nakshatra_end,
        },
        "yoga": {"name": PANCHANG_YOGA_NAMES[yoga_number - 1],
                 "number": yoga_number, "ends_at": yoga_end},
        "karana": {"name": karana_name, "number": karana_number,
                   "ends_at": karana_end},
        "sun_sign": SIGNS[int(sun_longitude // 30.0)],
        "moon_sign": SIGNS[int(moon_longitude // 30.0)],
        "moon_sign_ends_at": moon_sign_end,
        "ayanamsha_degrees": round(ayanamsha, 8),
        "ayanamsha_source": ephemeris_source(ayanamsha_flags),
        "note": "तिथि, नक्षत्र, योग और करण स्थानीय सूर्योदय के समय की निरयन लाहिड़ी गणना पर आधारित हैं। समाप्ति समय अनुमानित खगोलीय सीमा-पार समय है; स्थान और समय-क्षेत्र की शुद्धता आवश्यक है। यह पारंपरिक पंचांग है, वैज्ञानिक भविष्यवाणी नहीं।",
    }


def _tool_location_cache_key(latitude: float, longitude: float, local_day: date) -> str:
    """Stable cache identity scoped to rounded coordinates and the local calendar date."""
    raw = f"{round(latitude, 4):.4f}|{round(longitude, 4):.4f}|{local_day.isoformat()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


_INTERNATIONAL_LOCATION_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_INTERNATIONAL_LOCATION_CACHE_LOCK = Lock()
_INTERNATIONAL_LOCATION_CACHE_TTL = 3600.0
_INTERNATIONAL_LOCATION_CACHE_LIMIT = 256


def _parse_international_place(place: str) -> tuple[str, str | None, str] | None:
    """Accept City, Country or City, State/Region, Country; India stays on its legacy path."""
    parts = [part.strip() for part in str(place or "").split(",")]
    if len(parts) not in (2, 3) or any(not part for part in parts):
        return None
    city, country = parts[0], parts[-1]
    region = parts[1] if len(parts) == 3 else None
    if country.casefold() in {"india", "भारत", "in"}:
        return None
    return city, region, country


def _international_location_cache_get(key: str) -> dict[str, Any] | None:
    now = _time.monotonic()
    with _INTERNATIONAL_LOCATION_CACHE_LOCK:
        entry = _INTERNATIONAL_LOCATION_CACHE.get(key)
        if not entry:
            return None
        expires, value = entry
        if expires <= now:
            _INTERNATIONAL_LOCATION_CACHE.pop(key, None)
            return None
        return dict(value)


def _international_location_cache_put(key: str, value: dict[str, Any]) -> None:
    now = _time.monotonic()
    with _INTERNATIONAL_LOCATION_CACHE_LOCK:
        for item in [item for item, (expiry, _) in _INTERNATIONAL_LOCATION_CACHE.items() if expiry <= now]:
            _INTERNATIONAL_LOCATION_CACHE.pop(item, None)
        if len(_INTERNATIONAL_LOCATION_CACHE) >= _INTERNATIONAL_LOCATION_CACHE_LIMIT:
            oldest = min(_INTERNATIONAL_LOCATION_CACHE, key=lambda item: _INTERNATIONAL_LOCATION_CACHE[item][0])
            _INTERNATIONAL_LOCATION_CACHE.pop(oldest, None)
        _INTERNATIONAL_LOCATION_CACHE[key] = (now + _INTERNATIONAL_LOCATION_CACHE_TTL, dict(value))


def resolve_international_location(place: str) -> dict[str, Any] | None:
    """Resolve an explicitly non-India city/region/country with bounded timeout and cache."""
    parsed = _parse_international_place(place)
    if parsed is None:
        return None
    city, region, country = parsed
    cache_key = "|".join(part.casefold() for part in (city, region or "", country))
    cached = _international_location_cache_get(cache_key)
    if cached is not None:
        return cached
    params = {"city": city, "country": country, "format": "jsonv2",
              "addressdetails": "1", "limit": "8"}
    if region:
        params["state"] = region
    request = Request(
        "https://nominatim.openstreetmap.org/search?" + urlencode(params),
        headers={"User-Agent": "PrinceAstro/1.0 (international location lookup)",
                 "Accept": "application/json"},
    )
    try:
        with urlopen(request, timeout=6) as response:
            matches = json.loads(response.read().decode("utf-8"))
    except Exception:
        return None
    if not isinstance(matches, list):
        return None
    candidates = []
    for item in matches:
        if not isinstance(item, dict) or item.get("lat") is None or item.get("lon") is None:
            continue
        address = item.get("address") if isinstance(item.get("address"), dict) else {}
        returned_country = str(address.get("country") or "").casefold()
        returned_city = " ".join(str(address.get(key) or "") for key in
                                 ("city", "town", "village", "municipality", "hamlet")).casefold()
        returned_region = str(address.get("state") or address.get("region") or "").casefold()
        if country.casefold() not in returned_country:
            continue
        if city.casefold() not in returned_city and city.casefold() not in str(item.get("name") or "").casefold():
            continue
        if region and region.casefold() not in returned_region:
            continue
        try:
            latitude, longitude = float(item["lat"]), float(item["lon"])
            if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                continue
            timezone_name = resolve_timezone(latitude, longitude)
            if not timezone_name:
                continue
            ZoneInfo(timezone_name)
        except (TypeError, ValueError, KeyError):
            continue
        candidates.append((float(item.get("importance") or 0), {
            "latitude": latitude, "longitude": longitude,
            "display_name": ", ".join(part for part in (city, region, country) if part),
            "timezone": timezone_name,
            "resolution_type": str(item.get("type") or item.get("class") or "city"),
            "source": "OpenStreetMap Nominatim · international fallback",
        }))
    if not candidates:
        return None
    candidates.sort(key=lambda entry: entry[0], reverse=True)
    result = candidates[0][1]
    _international_location_cache_put(cache_key, result)
    return result


@app.get("/api/location/resolve")
def resolve_tool_location(place: str = Query(min_length=2, max_length=180)) -> dict[str, Any]:
    """Resolve a manually selected city/town or district for Panchang and Choghadiya."""
    cleaned = ", ".join(part.strip() for part in place.split(",") if part.strip())
    international = resolve_international_location(cleaned)
    if international is not None:
        return international
    is_district_query = bool(re.search(r"\bdistrict\b", cleaned, re.IGNORECASE))
    search_place = re.sub(r"\s+district\b", "", cleaned, flags=re.IGNORECASE).strip() if is_district_query else cleaned
    requested_parts = [part.casefold() for part in search_place.split(",")]
    query = quote(search_place, safe=",")
    request = Request(
        "https://nominatim.openstreetmap.org/search?q=" + query
        + "&format=jsonv2&addressdetails=1&limit=12",
        headers={"User-Agent": "PrinceAstro/1.0 (Panchang location lookup)",
                 "Accept": "application/json"},
    )
    candidates = []
    try:
        with urlopen(request, timeout=12) as response:
            matches = json.loads(response.read().decode("utf-8"))
        for item in matches if isinstance(matches, list) else []:
            if not isinstance(item, dict) or item.get("lat") is None or item.get("lon") is None:
                continue
            score = _geocoder_match_score(item, requested_parts)
            if not score[0]:
                continue
            place_type = str(item.get("type") or "").casefold()
            category = str(item.get("class") or "").casefold()
            if is_district_query and not (category == "place" and place_type in {"city", "town", "village", "municipality"}):
                continue
            precision = ({"city": 0, "town": 1, "village": 2, "municipality": 3}.get(place_type, 8)
                         if category == "place" else 10)
            candidates.append((score, precision, float(item.get("importance") or 0), item))
    except Exception:
        candidates = []
    if candidates:
        candidates.sort(key=lambda entry: (entry[0], -entry[1], entry[2]), reverse=True)
        item = candidates[0][3]
        latitude, longitude = float(item["lat"]), float(item["lon"])
        label = format_birthplace_display(item, cleaned)
        resolution_type = str(item.get("type") or item.get("class") or "geocoder")
        source = "OpenStreetMap Nominatim"
    else:
        if is_district_query:
            raise HTTPException(status_code=422, detail="इस जिले का मुख्यालय शहर नहीं मिला। कृपया जिला मुख्यालय का शहर, राज्य और देश लिखें।")
        try:
            item = geocode_birthplace(cleaned)
            latitude, longitude = float(item["lat"]), float(item["lon"])
            label = format_birthplace_display(item, cleaned)
            resolution_type = str(item.get("type") or item.get("class") or "geocoder fallback")
            source = "verified geocoder fallback"
        except Exception as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    timezone_name = resolve_timezone(latitude, longitude)
    if not timezone_name:
        raise HTTPException(status_code=422, detail="इस स्थान का स्थानीय समय क्षेत्र नहीं मिल पाया।")
    address = item.get("address") if isinstance(item, dict) else {}
    address = address if isinstance(address, dict) else {}
    village = (address.get("village") or address.get("hamlet") or address.get("town")
               or address.get("city") or address.get("municipality") or "")
    district = address.get("county") or address.get("district") or address.get("state_district") or ""
    state = address.get("state") or address.get("region") or ""
    country = address.get("country") or ""
    return {
        "latitude": latitude, "longitude": longitude, "display_name": label,
        "village": village, "district": district, "state": state, "country": country,
        "address": address,
        "timezone": timezone_name, "resolution_type": resolution_type, "source": source,
    }


@app.get("/api/panchang")
def panchang(latitude: float = Query(..., ge=-90, le=90),
             longitude: float = Query(..., ge=-180, le=180),
             target_date: date | None = None) -> dict[str, Any]:
    timezone_name = resolve_timezone(latitude, longitude)
    if not timezone_name:
        raise HTTPException(status_code=422, detail="लोकेशन का समय क्षेत्र नहीं मिल पाया।")
    local_day = target_date or datetime.now(ZoneInfo(timezone_name)).date()
    try:
        result = build_panchang(local_day, latitude, longitude)
        result["location_cache_key"] = _tool_location_cache_key(latitude, longitude, local_day)
        return result
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/choghadiya")
def choghadiya(latitude: float = Query(..., ge=-90, le=90),
               longitude: float = Query(..., ge=-180, le=180),
               target_date: date | None = None) -> dict[str, Any]:
    timezone_name = resolve_timezone(latitude, longitude)
    if not timezone_name:
        raise HTTPException(status_code=422, detail="लोकेशन का समय क्षेत्र नहीं मिल पाया।")
    local_day = target_date or datetime.now(ZoneInfo(timezone_name)).date()
    try:
        result = build_choghadiya(local_day, latitude, longitude)
        result["location_cache_key"] = _tool_location_cache_key(latitude, longitude, local_day)
        return result
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/daily-rashifal")
def daily_rashifal(timezone_name: str = Query("Asia/Kolkata"),
                   target_date: date | None = None) -> dict[str, Any]:
    try:
        zone = ZoneInfo(timezone_name)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="मान्य IANA time zone दें।") from exc
    today = target_date or datetime.now(zone).date()
    return build_daily_rashifal_for_date(today, timezone_name)


@app.get("/kundli")
def kundli_page() -> FileResponse:
    return FileResponse(ROOT / "kundli.html", media_type="text/html")


@app.get("/daily-rashifal")
def daily_rashifal_page() -> FileResponse:
    return FileResponse(ROOT / "daily-rashifal.html", media_type="text/html")


@app.get("/kundli-matching")
def kundli_matching_page() -> FileResponse:
    return FileResponse(ROOT / "kundli-matching.html", media_type="text/html")


@app.get("/choghadiya")
def choghadiya_guide_page() -> FileResponse:
    return FileResponse(ROOT / "choghadiya.html", media_type="text/html")


@app.get("/panchang")
def panchang_guide_page() -> FileResponse:
    return FileResponse(ROOT / "panchang.html", media_type="text/html")


@app.get("/avkahada")
def avkahada_guide_page() -> FileResponse:
    return FileResponse(ROOT / "avkahada.html", media_type="text/html")


@app.get("/googlef224ab4eb4986f61.html")
def google_site_verification() -> FileResponse:
    return FileResponse(ROOT / "googlef224ab4eb4986f61.html", media_type="text/html")


@app.get("/robots.txt")
def robots_txt() -> FileResponse:
    return FileResponse(ROOT / "robots.txt", media_type="text/plain")


@app.get("/sitemap.xml")
def sitemap_xml() -> FileResponse:
    return FileResponse(ROOT / "sitemap.xml", media_type="application/xml")


@app.get("/privacy-policy")
def privacy_policy() -> FileResponse:
    return FileResponse(ROOT / "privacy-policy.html", media_type="text/html")


@app.get("/terms")
def terms_of_use() -> FileResponse:
    return FileResponse(ROOT / "terms.html", media_type="text/html")


@app.get("/about")
def about_page() -> FileResponse:
    return FileResponse(ROOT / "about.html", media_type="text/html")


@app.get("/contact")
def contact_page() -> FileResponse:
    return FileResponse(ROOT / "contact.html", media_type="text/html")


@app.get("/")
def homepage() -> FileResponse:
    return FileResponse(ROOT / "index.html", headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0", "Pragma": "no-cache", "Expires": "0"})
@app.get("/ads.txt", include_in_schema=False)
def ads_txt() -> FileResponse:
    return FileResponse(ROOT / "ads.txt", media_type="text/plain; charset=utf-8")
         
