from __future__ import annotations

from datetime import date, datetime, time, timezone, timedelta
from zoneinfo import ZoneInfo
import json
import re
from urllib.parse import quote
from urllib.request import Request, urlopen
from pathlib import Path
from typing import Any

import swisseph as swe
from fastapi import FastAPI, HTTPException, Query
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
FLAGS = swe.FLG_SWIEPH | swe.FLG_SIDEREAL | swe.FLG_SPEED
TZ_FINDER = TimezoneFinder()


def resolve_timezone(latitude: float, longitude: float) -> str | None:
    """Resolve IANA timezone from validated geographic coordinates."""
    return TZ_FINDER.timezone_at(lat=latitude, lng=longitude)

app = FastAPI(title="PRINCE ASTRO API", version="0.3.0",
              description="Sidereal birth-chart calculations using Swiss Ephemeris.")

class KundliRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    birth_date: date
    birth_time: time
    place: str = Field(min_length=2, max_length=180)
    gender: str | None = Field(default=None, max_length=20)


def manglik_assessment(planets: list[dict[str, Any]], asc_sign_index: int) -> dict[str, Any]:
    """Screen Mars placements and report common mitigation rules without overstating them."""
    mars = next(p for p in planets if p["name"] == "मंगल")
    mars_sign = mars["sign_index"] % 12
    moon = next(p for p in planets if p["name"] == "चंद्र")
    venus = next(p for p in planets if p["name"] == "शुक्र")
    jupiter = next(p for p in planets if p["name"] == "गुरु")
    references = {
        "लग्न / Ascendant": asc_sign_index,
        "चंद्र / Moon": moon["sign_index"],
        "शुक्र / Venus": venus["sign_index"],
    }
    considered = {1, 2, 4, 7, 8, 12}
    placements = {label: ((mars_sign - sign_index) % 12) + 1
                  for label, sign_index in references.items()}
    flags = {label: house in considered for label, house in placements.items()}
    mitigation_candidates = []
    if mars_sign in {0, 7}:
        mitigation_candidates.append("मंगल अपनी राशि मेष/वृश्चिक में है; कुछ परंपराएँ इसे दोष-शमन मानती हैं।")
    if mars_sign == 9:
        mitigation_candidates.append("मंगल उच्च राशि मकर में है; कुछ परंपराएँ इसे दोष-शमन मानती हैं।")
    jupiter_to_mars = (mars_sign - (jupiter["sign_index"] % 12)) % 12 + 1
    if jupiter_to_mars in {1, 5, 7, 9}:
        mitigation_candidates.append("गुरु की युति/पाराशरी 5वीं, 7वीं या 9वीं दृष्टि मंगल पर है; कुछ परंपराएँ इसे दोष-शमन मानती हैं।")
    if mars_sign == (moon["sign_index"] % 12):
        mitigation_candidates.append("मंगल और चंद्र एक राशि में हैं; इस अपवाद को कुछ परंपराएँ मानती हैं।")
    if placements["लग्न / Ascendant"] == 2 and mars_sign in {2, 5}:
        mitigation_candidates.append("मंगल लग्न से दूसरे भाव में मिथुन/कन्या राशि में है; यह एक प्रचलित क्षेत्रीय दोष-शमन नियम है।")
    return {
        "mars_house_from_lagna": placements["लग्न / Ascendant"],
        "placements": placements,
        "flags": flags,
        "traditional_indicator": any(flags.values()),
        "mitigation_candidates": mitigation_candidates,
        "mitigation_note": "ये संभावित शमन-स्थितियाँ हैं, सार्वभौमिक दोष-भंग या स्वतः रद्दीकरण नहीं। अलग ग्रंथ/क्षेत्रीय पद्धतियाँ अलग परिणाम दे सकती हैं। उम्र 28 पर स्वतः दोष समाप्त मानने का नियम लागू नहीं किया गया है।",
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


def _parashari_aspects_sign(planet_name: str, distance: int) -> bool:
    """Sign-based Parashari graha drishti; Rahu/Ketu special aspects are omitted."""
    aspects = {"मंगल": {4, 7, 8}, "गुरु": {5, 7, 9}, "शनि": {3, 7, 10}}
    return distance in aspects.get(planet_name, {7})


def _nadi_cancellation_reasons(male: dict[str, Any], female: dict[str, Any]) -> list[str]:
    """Common Nadi exceptions; disputed Pada-Vedha pairs are not auto-cancelled."""
    mn, fn = male["moon_nakshatra"], female["moon_nakshatra"]
    mp = next(p for p in male["planets"] if p["name"] == "चंद्र")
    fp = next(p for p in female["planets"] if p["name"] == "चंद्र")
    ms, fs = mp["sign_index"] % 12, fp["sign_index"] % 12
    reasons = []
    if ms == fs and mn["number"] != fn["number"]:
        reasons.append("दोनों चंद्र राशियाँ समान, नक्षत्र अलग — प्रचलित नाड़ी-दोष अपवाद।")
    if mn["number"] == fn["number"] and ms != fs:
        reasons.append("नक्षत्र समान, चंद्र राशियाँ अलग — प्रचलित नाड़ी-दोष अपवाद।")
    if not reasons and mn["number"] == fn["number"] and ms == fs and mn["pada"] != fn["pada"]:
        reasons.append("नक्षत्र और चंद्र राशि समान, पाद अलग — अन्य अपवाद न होने पर चुनी गई परंपरा का अंतिम नाड़ी-दोष अपवाद।")
    return reasons


def build_kundli_dosha_assessment(manglik: dict[str, Any], planets: list[dict[str, Any]],
                                  asc_sign_index: int) -> dict[str, Any]:
    """Screen selected D1 indicators and disclose the specific cancellation checks used."""
    items = []
    detected_keys: set[str] = set()
    by_name = {p["name"]: p for p in planets}
    def add(name: str, reason: str, key: str, status: str = "संभावित पारंपरिक संकेत मिला") -> None:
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
        add("मंगल दोष", placements, "manglik")
        items[-1]["mitigation_candidates"] = manglik.get("mitigation_candidates", [])
        items[-1]["mitigation_note"] = manglik.get("mitigation_note", "")
    else:
        add("मंगल दोष की प्रारंभिक जाँच",
            "लग्न, चंद्र और शुक्र से सूचीबद्ध भावों में इस सरल जाँच को संकेत नहीं मिला।",
            "manglik", "इस सरल जाँच में संकेत नहीं मिला")

    rahu, ketu = by_name["राहु"]["longitude"], by_name["केतु"]["longitude"]
    classical = ["सूर्य", "चंद्र", "मंगल", "बुध", "गुरु", "शुक्र", "शनि"]
    classical_longitudes = [by_name[n]["longitude"] for n in classical]
    if _within_node_axis(classical_longitudes, rahu, ketu):
        add("कालसर्प योग/दोष का संभावित संकेत",
            "सात पारंपरिक ग्रह राहु-केतु के एक ही अर्ध-चाप में आते हैं। कुछ पद्धतियाँ राहु/केतु के साथ युति, ग्रह की अक्ष से दूरी या अपूर्ण कालसर्प को अलग तरह से देखती हैं।",
            "kaalsarpa")
    else:
        items.append({"name":"कालसर्प योग/दोष", "status":"इस गणितीय जाँच में संकेत नहीं मिला",
                      "reason":"सात पारंपरिक ग्रह राहु-केतु के एक ही अर्ध-चाप में नहीं हैं।",
                      "remedy":"कोई विशेष उपाय आवश्यक नहीं बताया जा रहा।"})

    grahan_found = False
    for luminary in ("सूर्य", "चंद्र"):
        for node in ("राहु", "केतु"):
            gap = _angle_distance(by_name[luminary]["longitude"], by_name[node]["longitude"])
            if gap <= 12:
                if not grahan_found:
                    add("ग्रहण योग का संभावित संकेत",
                        f"{luminary} और {node} के बीच लगभग {gap:.1f}° का अंतर है; प्रयुक्त सीमा 12° है।",
                        "grahan")
                    grahan_found = True
                break
    if not grahan_found:
        items.append({"name":"ग्रहण योग", "status":"प्रयुक्त 12° सीमा में संकेत नहीं मिला",
                      "reason":"सूर्य/चंद्र और राहु/केतु के बीच कोई कोणीय दूरी 12° या कम नहीं मिली।",
                      "remedy":"यह केवल चुनी गई सीमा की जाँच है।"})

    for title, first, second, key in [
        ("गुरु-चांडाल योग", "गुरु", "राहु", "guru_chandal"),
        ("गुरु-केतु युति का संकेत", "गुरु", "केतु", "guru_ketu"),
        ("श्रापित योग", "शनि", "राहु", "shrapit"),
        ("अंगारक योग", "मंगल", "राहु", "angarak"),
    ]:
        gap = _angle_distance(by_name[first]["longitude"], by_name[second]["longitude"])
        if gap <= 8:
            add(title, f"{first} और {second} के बीच लगभग {gap:.1f}° की युति (सरल 8° सीमा)।", key)
        else:
            items.append({"name":title, "status":"प्रयुक्त 8° सीमा में युति नहीं मिली",
                          "reason":f"{first} और {second} के बीच कोणीय दूरी {gap:.1f}° है।",
                          "remedy":"यह केवल चुनी गई युति-सीमा की जाँच है।"})

    moon = by_name["चंद्र"]
    moon_house = moon["house"]
    excluded = {"सूर्य", "चंद्र", "राहु", "केतु"}
    adjacent_houses = {(moon_house % 12) + 1, ((moon_house - 2) % 12) + 1}
    occupied_adjacent = [p["name"] for p in planets
                         if p["name"] not in excluded and p["house"] in adjacent_houses]
    kendras_from_moon = {moon_house, ((moon_house + 2) % 12) + 1,
                         ((moon_house + 5) % 12) + 1, ((moon_house + 8) % 12) + 1}
    occupied_moon_kendras = [p["name"] for p in planets
                             if p["name"] not in excluded and p["house"] in kendras_from_moon]
    occupied_lagna_kendras = [p["name"] for p in planets
                              if p["name"] not in excluded and p["house"] in {1, 4, 7, 10}]
    aspecting_moon = []
    for p in planets:
        if p["name"] in {"चंद्र", "राहु", "केतु"}:
            continue
        distance = ((moon["sign_index"] - p["sign_index"]) % 12) + 1
        if _parashari_aspects_sign(p["name"], distance):
            aspecting_moon.append(p["name"])
    kemadruma_exceptions = []
    if occupied_lagna_kendras:
        kemadruma_exceptions.append("लग्न से केंद्र में ग्रह: " + ", ".join(occupied_lagna_kendras))
    if occupied_moon_kendras:
        kemadruma_exceptions.append("चंद्र से केंद्र में ग्रह: " + ", ".join(occupied_moon_kendras))
    if aspecting_moon:
        kemadruma_exceptions.append("चंद्र पर पाराशरी ग्रह-दृष्टि: " + ", ".join(aspecting_moon))
    if not occupied_adjacent and not occupied_moon_kendras and not occupied_lagna_kendras and not aspecting_moon:
        add("केमद्रुम योग का संभावित संकेत",
            "चंद्र से दूसरे/बारहवें भाव में ग्रह नहीं, चंद्र से/लग्न से केंद्र खाली हैं और चुनी गई पाराशरी दृष्टि-जाँच में चंद्र पर ग्रह-दृष्टि नहीं मिली।",
            "kemadruma")
    else:
        items.append({"name":"केमद्रुम योग", "status":"चुनी गई अपवाद-जाँच से योग नहीं बनता/शमन संकेत",
                      "reason":"; ".join(kemadruma_exceptions) if kemadruma_exceptions else
                               "चंद्र से दूसरे या बारहवें भाव में पारंपरिक ग्रह उपस्थित हैं।",
                      "remedy":"यह चुनी गई पाराशरी जाँच है; अलग ग्रंथों में नियमों का दायरा बदलता है।"})

    return {
        "checked": ["मंगल", "कालसर्प (राहु-केतु अक्ष)", "ग्रहण (सूर्य/चंद्र-राहु/केतु)",
                    "गुरु-चांडाल", "गुरु-केतु युति", "श्रापित (शनि-राहु)", "अंगारक (मंगल-राहु)",
                    "केमद्रुम (चंद्र के 2/12, केंद्र, लग्न-केंद्र और पाराशरी दृष्टि)"],
        "items": items,
        "not_found": [label for key, label in {
            "manglik": "मंगल दोष की प्रारंभिक जाँच",
            "kaalsarpa": "कालसर्प योग/दोष",
            "grahan": "ग्रहण योग", "guru_chandal": "गुरु-चांडाल योग",
            "guru_ketu": "गुरु-केतु युति", "shrapit": "श्रापित योग",
            "angarak": "अंगारक योग", "kemadruma": "केमद्रुम योग"
        }.items() if key not in detected_keys],
        "not_assessed": ["पितृ दोष (एक सार्वभौमिक गणितीय नियम नहीं)", "D9/नवांश में दोष-भंग",
                         "दशा-आधारित दोष", "राहु-केतु के वैकल्पिक दृष्टि-मत", "विभिन्न क्षेत्रीय नियम"],
        "cancellation_method": "Nadi: same-rashi/different-nakshatra, same-nakshatra/different-rashi, and different-pada except 1-4/2-3 Pada-Vedha pairs. Manglik: report own/exalted Mars and Jupiter conjunction/Parashari aspect as mitigation candidates, not automatic cancellation. Kemadruma: Moon 2/12, Moon/Lagna kendras and sign-based Parashari aspects.",
        "note": "ये चुनी हुई पारंपरिक D1 जाँचें हैं, सार्वभौमिक निर्णय नहीं। ग्रह-बल, पूर्ण दृष्टि, नवांश, दशा, दोष-भंग और क्षेत्रीय परंपरा के बिना अंतिम निष्कर्ष न मानें।",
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


def navamsa_info(degrees: float) -> dict[str, Any]:
    """Calculate D9 sign using the classical movable/fixed/dual sign sequence."""
    value = norm(degrees)
    sign_index = int(value // 30)
    within_sign = value % 30
    navamsa_part = min(8, int(within_sign / (30.0 / 9.0)))
    modality = sign_index % 3
    start_sign = sign_index if modality == 0 else (sign_index + 8) % 12 if modality == 1 else (sign_index + 4) % 12
    navamsa_sign = (start_sign + navamsa_part) % 12
    return {
        "sign": SIGNS[navamsa_sign],
        "sign_index": navamsa_sign,
        "navamsa_number_in_sign": navamsa_part + 1,
        "degree": min(29.9999, round((within_sign % (30.0 / 9.0)) * 9.0, 4)),
    }


VIMSHOTTARI_SEQUENCE = [
    ("केतु", 7), ("शुक्र", 20), ("सूर्य", 6), ("चंद्र", 10), ("मंगल", 7),
    ("राहु", 18), ("गुरु", 16), ("शनि", 19), ("बुध", 17),
]


def build_vimshottari_dasha(moon_longitude: float, birth_utc: datetime,
                            periods_to_show: int = 9) -> dict[str, Any]:
    """Calculate starting Mahadasha balance and subsequent periods (365.2425-day year)."""
    span = 360.0 / 27.0
    position = norm(moon_longitude) / span
    nakshatra_index = min(26, int(position))
    progress = position - nakshatra_index
    lord_index = nakshatra_index % 9
    lord, years = VIMSHOTTARI_SEQUENCE[lord_index]
    balance_years = years * (1.0 - progress)
    cursor = birth_utc
    periods = []
    for offset in range(min(periods_to_show, 9)):
        sequence_index = (lord_index + offset) % 9
        current_lord, full_years = VIMSHOTTARI_SEQUENCE[sequence_index]
        duration_years = balance_years if offset == 0 else full_years
        end = cursor + timedelta(days=duration_years * 365.2425)
        periods.append({
            "lord": current_lord,
            "start": cursor.isoformat(),
            "end": end.isoformat(),
            "duration_years": round(duration_years, 6),
            "is_birth_balance": offset == 0,
        })
        cursor = end
    return {
        "system": "विंशोत्तरी महादशा (120-वर्षीय क्रम)",
        "birth_nakshatra": NAKSHATRAS[nakshatra_index],
        "birth_nakshatra_progress": round(progress, 8),
        "balance_at_birth_years": round(balance_years, 6),
        "periods": periods,
        "method_note": "गणना चंद्रमा के जन्म नक्षत्र और उसके भीतर की स्थिति से की गई है। अवधि के लिए 365.2425 दिन का वर्ष लिया गया है; अलग पंचांग/सॉफ्टवेयर में वर्ष-परिभाषा और अयनांश से मामूली अंतर संभव है। यह केवल महादशा क्रम है, पूर्ण अंतर्दशा/प्रत्यंतर दशा या फलादेश नहीं।",
    }


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "PRINCE ASTRO API"}


def geocode_birthplace(place: str) -> dict[str, Any]:
    """Use a secondary free geocoder when the primary service is unavailable or rate-limited."""
    query = quote(place.strip())
    nominatim = Request(
        "https://nominatim.openstreetmap.org/search?q=" + query + "&format=jsonv2&addressdetails=1&limit=5",
        headers={"User-Agent": "PrinceAstro/1.0 (birth chart location lookup)", "Accept": "application/json"}
    )
    try:
        with urlopen(nominatim, timeout=12) as response:
            matches = json.loads(response.read().decode("utf-8"))
        if matches:
            return matches[0]
    except Exception:
        pass

    photon = Request(
        "https://photon.komoot.io/api/?q=" + query + "&limit=5",
        headers={"User-Agent": "PrinceAstro/1.0 (birth chart location lookup)", "Accept": "application/json"}
    )
    try:
        with urlopen(photon, timeout=12) as response:
            result = json.loads(response.read().decode("utf-8"))
        features = result.get("features") or []
        if features:
            feature = features[0]
            coordinates = feature.get("geometry", {}).get("coordinates", [])
            if len(coordinates) >= 2:
                properties = feature.get("properties", {})
                label = ", ".join(str(properties[k]) for k in
                                  ("name", "city", "state", "country")
                                  if properties.get(k))
                return {"lat": str(coordinates[1]), "lon": str(coordinates[0]),
                        "display_name": label or place.strip()}
    except Exception:
        pass
    raise ValueError("जन्मस्थान नहीं मिला या लोकेशन सेवा उपलब्ध नहीं है। शहर, राज्य और देश लिखकर दोबारा प्रयास करें।")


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

        # Resolve birthplace; fall back if the primary geocoder is unavailable or rate-limited.
        selected_place = geocode_birthplace(payload.place)
        latitude = float(selected_place["lat"])
        birth_longitude = float(selected_place["lon"])
        if not (-90 <= latitude <= 90 and -180 <= birth_longitude <= 180):
            raise ValueError("जन्मस्थान के निर्देशांक मान्य नहीं हैं।")
        timezone_name = resolve_timezone(latitude, birth_longitude)
        if not timezone_name:
            raise ValueError("इस जन्मस्थान का समय-क्षेत्र निर्धारित नहीं हो पाया।")
        local_dt = datetime.combine(payload.birth_date, payload.birth_time).replace(tzinfo=ZoneInfo(timezone_name))
        utc_dt = local_dt.astimezone(timezone.utc)
        hour = utc_dt.hour + utc_dt.minute / 60 + utc_dt.second / 3600
        jd = swe.julday(utc_dt.year, utc_dt.month, utc_dt.day, hour, swe.GREG_CAL)

        swe.set_sid_mode(swe.SIDM_LAHIRI)
        _, ayanamsha = swe.get_ayanamsa_ex_ut(jd, swe.FLG_SWIEPH | swe.FLG_SPEED)
        planets: list[dict[str, Any]] = []
        longitudes: dict[str, float] = {}

        for label, planet_id in PLANETS:
            values, returned_flags = swe.calc_ut(jd, planet_id, FLAGS)
            planet_longitude = norm(values[0])
            longitudes[label] = planet_longitude
            item = {
                "name": label,
                **sign_info(planet_longitude),
                "nakshatra": nakshatra_info(planet_longitude),
                "retrograde": values[3] < 0,
            }
            planets.append(item)

        rahu = longitudes["राहु"]
        ketu = norm(rahu + 180.0)
        planets.extend([
            {"name": "केतु", **sign_info(ketu), "nakshatra": nakshatra_info(ketu), "retrograde": True}
        ])

        cusps, angles = swe.houses_ex(jd, latitude, birth_longitude, b"P", swe.FLG_SIDEREAL)
        ascendant = norm(angles[0])
        mc = norm(angles[1])
        sun_moon_gap = norm(longitudes["चंद्र"] - longitudes["सूर्य"])
        tithi_number = int(sun_moon_gap // 12) + 1
        paksha = "शुक्ल पक्ष" if sun_moon_gap < 180 else "कृष्ण पक्ष"
        tithi_names = ["प्रतिपदा", "द्वितीया", "तृतीया", "चतुर्थी", "पंचमी", "षष्ठी",
                       "सप्तमी", "अष्टमी", "नवमी", "दशमी", "एकादशी", "द्वादशी",
                       "त्रयोदशी", "चतुर्दशी", "पूर्णिमा/अमावस्या"]
        tithi_paksha_number = ((tithi_number - 1) % 15) + 1
        tithi_label = tithi_names[tithi_paksha_number - 1]
        manglik = manglik_assessment(planets, int(ascendant // 30))

        return {
            "name": payload.name.strip(),
            "gender": payload.gender,
            "birth_date": payload.birth_date.isoformat(),
            "birth_time": payload.birth_time.isoformat(),
            "system": "निरयन (Lahiri ayanamsha)",
            "birthplace": payload.place.strip(),
            "resolved_place": selected_place.get("display_name", payload.place.strip()),
            "resolved_coordinates": {"latitude": latitude, "longitude": birth_longitude},
            "timezone": timezone_name,
            "utc_datetime": utc_dt.isoformat(),
            "ayanamsha_degrees": round(ayanamsha, 6),
            "ascendant": {**sign_info(ascendant), "nakshatra": nakshatra_info(ascendant)},
            "midheaven": sign_info(mc),
            "moon_sign": sign_info(longitudes["चंद्र"])["sign"],
            "moon_nakshatra": nakshatra_info(longitudes["चंद्र"]),
            "tithi": {"name": tithi_label, "paksha": paksha, "number": tithi_paksha_number,
                      "lunar_day_number": tithi_number},
            "planets": [
                {**planet, "house": ((planet["sign_index"] - int(ascendant // 30)) % 12) + 1}
                for planet in planets
            ],
            "house_cusps": [sign_info(float(cusp)) for cusp in cusps],
            "navamsa": {
                "ascendant": navamsa_info(ascendant),
                "planets": [{ "name": planet["name"], **navamsa_info(planet["longitude"]) }
                            for planet in planets],
                "house_method": "D9 whole-sign houses from Navamsa Lagna",
            },
            "vimshottari_dasha": build_vimshottari_dasha(longitudes["चंद्र"], utc_dt),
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
            ], int(ascendant // 30)),
            "chart_method": "D1 whole-sign house mapping from sidereal Lagna; Placidus cusps are separately included for reference.",
            "calculation_note": "गणना निरयन राशि-पद्धति और लाहिड़ी अयनांश पर आधारित है। परिणाम जन्म समय, जन्मस्थान के निर्देशांक और स्थानीय समय-क्षेत्र की शुद्धता पर निर्भर करते हैं।"
        }
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Kundli calculation failed: {exc}") from exc





class KundliMatchRequest(BaseModel):
    male: KundliRequest
    female: KundliRequest


# Traditional Ashtakoota reference tables (nakshatra order follows NAKSHATRAS above).
# Standard 27-nakshatra Gana sequence: Deva, Manushya, Rakshasa.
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
_NADI = ["आदि","मध्य","अंत्य","अंत्य","मध्य","आदि"] * 4 + ["आदि","मध्य","अंत्य"]
_SIGN_LORD = ["मंगल","शुक्र","बुध","चंद्र","सूर्य","बुध","शुक्र","मंगल","गुरु","शनि","शनि","गुरु"]
_FRIENDS = {
    "सूर्य":{"मित्र":{"चंद्र","मंगल","गुरु"},"शत्रु":{"शुक्र","शनि"}},
    "चंद्र":{"मित्र":{"सूर्य","बुध","मंगल","गुरु","शुक्र","शनि"},"शत्रु":set()},
    "मंगल":{"मित्र":{"सूर्य","चंद्र","गुरु"},"शत्रु":{"बुध"}},
    "बुध":{"मित्र":{"सूर्य","शुक्र"},"शत्रु":{"चंद्र"}},
    "गुरु":{"मित्र":{"सूर्य","चंद्र","मंगल"},"शत्रु":{"बुध","शुक्र"}},
    "शुक्र":{"मित्र":{"बुध","शनि"},"शत्रु":{"सूर्य","चंद्र"}},
    "शनि":{"मित्र":{"बुध","शुक्र"},"शत्रु":{"सूर्य","चंद्र","मंगल"}},
}
_MAITRI_ORDER = ["सूर्य", "चंद्र", "मंगल", "बुध", "गुरु", "शुक्र", "शनि"]
# Rows: bride's Moon-sign lord; columns: groom's Moon-sign lord.
_MAITRI_MATRIX = [
    [5, 5, 5, 4, 5, 0, 0],
    [5, 5, 4, 1, 4, 0.5, 0.5],
    [5, 4, 5, 0.5, 5, 3, 0.5],
    [4, 1, 0.5, 5, 0.5, 5, 4],
    [5, 4, 5, 0.5, 5, 0.5, 3],
    [0, 0.5, 3, 5, 0.5, 5, 5],
    [0, 0.5, 0.5, 4, 3, 5, 5],
]
_MAITRI_SCORE = {
    bride: {groom: _MAITRI_MATRIX[i][j] for j, groom in enumerate(_MAITRI_ORDER)}
    for i, bride in enumerate(_MAITRI_ORDER)
}
_GANA_SCORE = {
    # Rows: bride's gana; columns: groom's gana.
    "देव": {"देव": 6.0, "मनुष्य": 4.0, "राक्षस": 2.0},
    "मनुष्य": {"देव": 5.0, "मनुष्य": 6.0, "राक्षस": 1.0},
    "राक्षस": {"देव": 0.0, "मनुष्य": 0.0, "राक्षस": 6.0},
}
_VARNA = ["क्षत्रिय","वैश्य","शूद्र","ब्राह्मण","क्षत्रिय","वैश्य",
          "शूद्र","ब्राह्मण","क्षत्रिय","वैश्य","शूद्र","ब्राह्मण"]
# Vashya grouping and scoring convention: five groups; Sagittarius/Capricorn split at 15 degrees.
# Matrix orientation is bride (row) x groom (column); other classical tables differ.
_VASHYA_ORDER = ["चतुष्पद", "मानव", "जलचर", "वनचर", "कीट"]
_VASHYA_MATRIX = [
    [2.0, 1.0, 1.0, 0.0, 1.0],
    [1.0, 2.0, 0.5, 0.0, 1.0],
    [1.0, 0.5, 2.0, 1.0, 1.0],
    [0.0, 0.0, 1.0, 2.0, 0.0],
    [1.0, 0.0, 1.0, 0.0, 2.0],
]

# Muhurta Chintamani-style 14-yoni scoring table, bride (row) x groom (column).
_YONI_ORDER = ["घोड़ा", "भैंस", "सिंह", "हाथी", "भेड़", "बंदर", "नेवला",
               "सर्प", "हिरण", "कुत्ता", "बिल्ली", "चूहा", "बाघ", "गाय"]
_YONI_INDEX = {name: index for index, name in enumerate(_YONI_ORDER)}
_YONI_MATRIX = [
    [4,0,1,2,3,2,2,1,3,2,3,3,1,3],
    [0,4,1,3,3,2,2,2,3,2,2,2,1,3],
    [1,1,4,0,1,2,2,2,1,1,2,1,2,1],
    [2,3,0,4,2,2,2,2,2,2,3,2,1,2],
    [3,3,1,2,4,0,3,1,3,2,3,2,1,3],
    [2,2,2,2,0,4,2,1,2,2,2,2,1,2],
    [2,2,2,2,3,2,4,0,2,1,2,2,2,2],
    [1,2,2,2,1,1,0,4,1,1,1,1,2,1],
    [3,3,1,2,3,2,2,1,4,0,2,2,1,2],
    [2,2,1,2,2,2,1,1,0,4,1,1,1,1],
    [3,2,2,3,3,2,2,1,2,1,4,0,2,2],
    [3,2,1,2,2,2,2,1,2,1,0,4,2,2],
    [1,1,2,1,1,1,2,2,1,1,2,2,4,0],
    [3,3,1,2,3,2,2,1,2,1,2,2,0,4],
]

def _vashya_group(sign_index: int, moon_longitude: float | None = None) -> str:
    """Return the five-group Vashya class, splitting Sagittarius/Capricorn at 15°."""
    sign = sign_index % 12
    within_sign = (norm(moon_longitude) % 30.0) if moon_longitude is not None else 0.0
    if sign in {0, 1}: return "चतुष्पद"
    if sign in {2, 5, 6, 10}: return "मानव"
    if sign in {3, 11}: return "जलचर"
    if sign == 4: return "वनचर"
    if sign == 7: return "कीट"
    if sign == 8: return "मानव" if within_sign < 15.0 else "चतुष्पद"
    if sign == 9: return "चतुष्पद" if within_sign < 15.0 else "जलचर"
    raise ValueError("Invalid Moon sign index")

def _adult_on(date_of_birth: date, today: date) -> bool:
    return (today.year, today.month, today.day) >= (
        date_of_birth.year + 18, date_of_birth.month, date_of_birth.day)

def _koota(name: str, score: float, maximum: float, detail: str) -> dict[str, Any]:
    return {"name": name, "score": score, "maximum": maximum, "detail": detail}

def ashtakoota_match(male: dict[str, Any], female: dict[str, Any]) -> dict[str, Any]:
    """Compute a transparent traditional 36-point Ashtakoota summary from Moon data."""
    mi = male["moon_nakshatra"]["number"] - 1
    fi = female["moon_nakshatra"]["number"] - 1
    mmoon = next(p["sign_index"] for p in male["planets"] if p["name"] == "चंद्र")
    fmoon = next(p["sign_index"] for p in female["planets"] if p["name"] == "चंद्र")
    # Varna: bride's varna should not rank above the groom's in the classical rule.
    varna_order = {"ब्राह्मण":4,"क्षत्रिय":3,"वैश्य":2,"शूद्र":1}
    varna = 1.0 if varna_order[_VARNA[fmoon]] <= varna_order[_VARNA[mmoon]] else 0.0
    male_moon = next(p for p in male["planets"] if p["name"] == "चंद्र")
    female_moon = next(p for p in female["planets"] if p["name"] == "चंद्र")
    mv = _vashya_group(mmoon, male_moon.get("longitude"))
    fv = _vashya_group(fmoon, female_moon.get("longitude"))
    vashya = _VASHYA_MATRIX[_VASHYA_ORDER.index(fv)][_VASHYA_ORDER.index(mv)]
    def tara_score(start: int, end: int) -> float:
        count = (end - start) % 27 + 1
        tara = (count - 1) % 9 + 1
        return 1.5 if tara in {2,4,6,8,9} else 0.0
    tara = tara_score(mi, fi) + tara_score(fi, mi)
    my, fy = _YONI[mi], _YONI[fi]
    yoni = float(_YONI_MATRIX[_YONI_INDEX[fy]][_YONI_INDEX[my]])
    # Directional Gana scoring: bride's gana is the row, groom's is the column.
    gana = _GANA_SCORE[_GANA[fi]][_GANA[mi]]
    nadi = 8.0 if _NADI[mi] != _NADI[fi] else 0.0
    nadi_dosha = nadi == 0.0
    nadi_exceptions = _nadi_cancellation_reasons(male, female) if nadi_dosha else []
    nadi_cancelled = bool(nadi_exceptions)
    distance = (fmoon - mmoon) % 12 + 1
    reverse_distance = (mmoon - fmoon) % 12 + 1
    bhakoot_bad = tuple(sorted((distance, reverse_distance))) in {(2,12),(5,9),(6,8)}
    ml, fl = _SIGN_LORD[mmoon], _SIGN_LORD[fmoon]
    clean_nadi = (not nadi_dosha) or nadi_cancelled
    bride_to_groom = (mmoon - fmoon) % 12 + 1
    friendly_6_8 = ((fmoon % 2 == 0 and bride_to_groom == 8) or
                    (fmoon % 2 == 1 and bride_to_groom == 6))
    if ml == fl:
        bhakoot_exception = "दोनों चंद्र राशियों का स्वामी एक ही ग्रह है।"
    else:
        m_to_f = "मित्र" if fl in _FRIENDS[ml]["मित्र"] else "शत्रु" if fl in _FRIENDS[ml]["शत्रु"] else "सम"
        f_to_m = "मित्र" if ml in _FRIENDS[fl]["मित्र"] else "शत्रु" if ml in _FRIENDS[fl]["शत्रु"] else "सम"
        bhakoot_exception = ("दोनों चंद्र-राशि स्वामी परस्पर प्राकृतिक मित्र हैं।"
                             if m_to_f == f_to_m == "मित्र" else None)
    if friendly_6_8:
        bhakoot_exception = "यह चुनी गई पद्धति के अनुसार अनुकूल 6/8 राशि-युग्म है।"
    bhakoot_cancelled = bool(bhakoot_bad and clean_nadi and bhakoot_exception)
    if not clean_nadi:
        bhakoot_exception = None
    bhakoot = 0.0 if bhakoot_bad else 7.0
    maitri = _MAITRI_SCORE[fl][ml]
    items = [
        _koota("वर्ण / Varna",varna,1,"चंद्र राशि के पारंपरिक वर्ण वर्गीकरण से।"),
        _koota("वश्य / Vashya",vashya,2,"पाँच वश्य वर्ग; धनु/मकर में 15° विभाजन। चुनी गई दिशात्मक तालिका में पंक्ति वधू और स्तंभ वर है; अन्य ग्रंथों में मतभेद हैं।"),
        _koota("तारा / Tara",tara,3,"दोनों नक्षत्रों की परस्पर नवतारा गणना से।"),
        _koota("योनि / Yoni",yoni,4,"27 नक्षत्रों की 14 योनियों और प्रकाशित 14×14 अंक तालिका से; 0 अंक सात पारंपरिक शत्रु-युग्म दर्शाते हैं।"),
        _koota("गण / Gana",gana,6,"देव, मनुष्य और राक्षस गण वर्गीकरण से।"),
        _koota("मैत्री / Graha Maitri",maitri,5,"दोनों चंद्र राशियों के स्वामियों की प्राकृतिक मित्रता से।"),
        _koota("भकूट / Bhakoot",bhakoot,7,"चंद्र राशियों के 2/12, 5/9 और 6/8 संबंधों से।"),
        _koota("नाड़ी / Nadi",nadi,8,"नक्षत्र की आदि, मध्य या अंत्य नाड़ी से।"),
    ]
    total = round(sum(x["score"] for x in items), 1)
    # Classical cancellation marks a zero as cancelled; it does not restore koota points.
    adjusted_total = total
    dosha_findings = []
    if yoni == 0:
        dosha_findings.append({
            "name": "योनि दोष का पारंपरिक संकेत",
            "reason": f"नक्षत्र-योनि युग्म {my}–{fy} चुनी गई तालिका में महान शत्रु युग्म है।",
            "remedy": "यह केवल चुनी गई अष्टकूट तालिका का संकेत है; अलग परंपराओं में व्याख्या बदल सकती है। इसे किसी संबंध का अंतिम निर्णय न मानें।",
            "remedy_levels": remedy_levels_for("nadi"),
        })
    if nadi_dosha:
        dosha_findings.append({
            "name": "नाड़ी दोष का पारंपरिक संकेत",
            "reason": "दोनों नक्षत्र एक ही नाड़ी वर्ग में हैं।",
            "status": "चुनी गई पद्धति में अपवाद लागू — संकेत शमित" if nadi_cancelled else "इस चुनी गई जाँच में अपवाद नहीं मिला",
            "cancellation_reasons": nadi_exceptions,
            "remedy": "नाड़ी दोष-भंग के नियम परंपरा के अनुसार बदलते हैं; इसे किसी रिश्ते का अंतिम निर्णय न मानें।",
            "remedy_levels": remedy_levels_for("nadi"),
        })
    if bhakoot_bad:
        dosha_findings.append({
            "name": "भकूट दोष का पारंपरिक संकेत",
            "reason": "चंद्र राशियों का संबंध पारंपरिक 2/12, 5/9 या 6/8 वर्ग में आया है।",
            "status": "चुनी गई पद्धति में अपवाद लागू — संकेत शमित" if bhakoot_cancelled else "इस चुनी गई जाँच में अपवाद नहीं मिला",
            "cancellation_reasons": [bhakoot_exception] if bhakoot_cancelled else [],
            "remedy": "भकूट दोष-भंग की परंपराएँ अलग हैं; इसे किसी रिश्ते का अंतिम निर्णय न मानें।",
            "remedy_levels": remedy_levels_for("bhakoot"),
        })
    return {"total":total,"adjusted_total":adjusted_total,"maximum":36,"kootas":items,"dosha_findings":dosha_findings,
            "cancellation_checks":{"nadi":{"raw_dosha":nadi_dosha,"cancelled":nadi_cancelled,"reasons":nadi_exceptions},
                                   "bhakoot":{"raw_dosha":bhakoot_bad,"cancelled":bhakoot_cancelled,
                                              "reasons":[bhakoot_exception] if bhakoot_cancelled else []}},
            "interpretation":"कच्चा स्कोर परंपरागत अष्टकूट के 36 अंकों का है। समायोजित स्कोर केवल इस रिपोर्ट में घोषित नाड़ी/भकूट अपवादों को लागू करता है; अलग ग्रंथों/क्षेत्रीय परंपराओं में नियम बदल सकते हैं। इसे विवाह होने/न होने की गारंटी न मानें।",
            "moon_signs":{"male":SIGNS[mmoon],"female":SIGNS[fmoon]},
            "nakshatras":{"male":male["moon_nakshatra"]["name"],"female":female["moon_nakshatra"]["name"]},
            "nadi_dosha":nadi_dosha,"nadi_cancelled":nadi_cancelled,
            "bhakoot_dosha":bhakoot_bad,"bhakoot_cancelled":bhakoot_cancelled,
            "yoni_dosha":yoni == 0}

@app.post("/api/kundli-match")
def kundli_match(payload: KundliMatchRequest) -> dict[str, Any]:
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    if not _adult_on(payload.male.birth_date, today) or not _adult_on(payload.female.birth_date, today):
        raise HTTPException(status_code=422, detail="यह मिलान केवल 18 वर्ष या उससे अधिक आयु के वयस्कों के लिए उपलब्ध है।")
    male_chart = create_kundli(payload.male)
    female_chart = create_kundli(payload.female)
    matching = ashtakoota_match(male_chart, female_chart)
    return {
        "male": male_chart,
        "female": female_chart,
        "matching": matching,
        "manglik_comparison": {
            "male": male_chart["manglik"],
            "female": female_chart["manglik"],
            "both_have_traditional_indicator": (
                male_chart["manglik"]["traditional_indicator"]
                and female_chart["manglik"]["traditional_indicator"]
            ),
            "either_has_traditional_indicator": (
                male_chart["manglik"]["traditional_indicator"]
                or female_chart["manglik"]["traditional_indicator"]
            ),
            "note": "मंगल दोष के नियम, अपवाद और निरस्तीकरण परंपरा/ज्योतिषी के अनुसार बदलते हैं; यह केवल प्रारंभिक संकेत है।"
        },
        "method": "Lahiri sidereal / Swiss Ephemeris; whole-sign D1 houses; traditional approximate Ashtakoota"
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
            5: "प्यार और अपनापन जताने के लिए समय निकालें। मन की बात सम्मान से कहें।",
            7: "रिश्ते में सामने वाले की बात भी सुनें। किसी गलतफहमी को बातचीत से सुलझाएँ।",
            11: "दोस्तों और जान-पहचान के जरिए मेलजोल बढ़ाएँ, लेकिन नए जुड़ाव में जल्दबाजी न करें।",
            12: "निजी समय और भावनात्मक सीमाओं का सम्मान करें। शांत होकर बात करना बेहतर रहेगा।",
            2: "परिवार या साथी से बात करते समय शब्दों का ध्यान रखें। छोटी बात को बढ़ने न दें।",
        },
    },
    "career": {
        "title": "💼 नौकरी और करियर",
        "houses": [10, 6, 3, 9, 11, 2],
        "planets": ["सूर्य", "शनि", "बुध", "गुरु", "मंगल"],
        "house_text": {
            10: "काम की जिम्मेदारी और नतीजों पर ध्यान दें। एक जरूरी काम पहले पूरा करें।",
            6: "रोजमर्रा के काम व्यवस्थित रखें और सहकर्मियों के साथ तालमेल बनाएँ।",
            3: "बातचीत, लिखने, सीखने और छोटे प्रयासों से काम आगे बढ़ाएँ।",
            9: "नई skill, training या अनुभवी व्यक्ति की सलाह से आगे की दिशा साफ करें।",
            11: "टीम और professional contacts से उपयोगी बातचीत करें।",
            2: "अपनी बात, काम की शर्तें और जरूरी कागज़ात स्पष्ट रखें।",
        },
    },
    "business": {
        "title": "🏪 व्यापार और कारोबार",
        "houses": [7, 10, 2, 11, 3, 6],
        "planets": ["बुध", "गुरु", "शनि", "मंगल", "शुक्र"],
        "house_text": {
            7: "ग्राहकों और साझेदारों से साफ बात करें। किसी समझौते की शर्तें पढ़कर ही तय करें।",
            10: "काम की योजना, गुणवत्ता और समय पर डिलीवरी पर ध्यान दें।",
            2: "दाम, भुगतान और नकदी के हिसाब को ध्यान से जाँचें।",
            11: "पुराने ग्राहकों से संपर्क और नए उपयोगी संपर्क बनाने पर ध्यान दें।",
            3: "प्रचार, फोन और follow-up से जुड़े छोटे काम पूरे करें।",
            6: "स्टॉक, कर्मचारियों और रोज के संचालन की सूची जाँचें।",
        },
    },
    "money": {
        "title": "💰 धन और खर्च",
        "houses": [2, 11, 8, 12, 5],
        "planets": ["गुरु", "शुक्र", "बुध", "शनि", "मंगल"],
        "house_text": {
            2: "आज खर्च और बचत का हिसाब देखें। जरूरी भुगतान को पहले रखें।",
            11: "आय, बकाया रकम और मिलने वाले भुगतान का रिकॉर्ड अपडेट करें।",
            8: "साझा धन, उधार, टैक्स या किसी आर्थिक कागज़ पर अतिरिक्त जाँच करें।",
            12: "बिना जरूरत खरीदारी से बचें और छोटे खर्चों पर नजर रखें।",
            5: "बड़ा आर्थिक जोखिम लेने से पहले पूरी जानकारी और अपना बजट देखें।",
        },
    },
    "family": {
        "title": "🏡 परिवार और घर",
        "houses": [4, 2, 9, 7, 12],
        "planets": ["चंद्र", "शुक्र", "गुरु", "शनि", "सूर्य"],
        "house_text": {
            4: "घर के जरूरी काम निपटाएँ और परिवार के साथ कुछ शांत समय बिताएँ।",
            2: "परिवार की बातचीत और साझा खर्चों में धैर्य और स्पष्टता रखें।",
            9: "बुजुर्गों की बात सुनें और परिवार की किसी योजना पर सलाह लें।",
            7: "घर के फैसले मिल-बैठकर करें। सबकी जरूरतों को जगह दें।",
            12: "व्यस्तता के बीच परिवार और अपने आराम के लिए समय निकालें।",
        },
    },
    "wellbeing": {
        "title": "🌿 स्वास्थ्य और दिनचर्या",
        "houses": [1, 6, 12, 8, 3],
        "planets": ["चंद्र", "सूर्य", "शनि", "मंगल", "शुक्र"],
        "house_text": {
            1: "दिन की शुरुआत व्यवस्थित रखें और अपनी ऊर्जा के अनुसार काम बाँटें।",
            6: "खाने, पानी, नींद और रोज की दिनचर्या में नियमितता बनाए रखें।",
            12: "आराम और पर्याप्त नींद के लिए समय रखें। जरूरत से ज्यादा काम न लें।",
            8: "थकान महसूस हो तो विराम लें और काम धीरे-धीरे करें।",
            3: "लंबे समय तक बैठे रहने के बीच छोटे विराम और हलचल रखें।",
        },
    },
}
PLANET_PLAIN_ADVICE = {
    "सूर्य": "अपनी जिम्मेदारी लें और बात साफ रखें।",
    "चंद्र": "भावना में तुरंत प्रतिक्रिया देने के बजाय थोड़ा ठहरें।",
    "मंगल": "जल्दबाजी और तीखी भाषा से बचें; ऊर्जा को काम में लगाएँ।",
    "बुध": "बातचीत, संदेश और कागज़ात ध्यान से जाँचें।",
    "गुरु": "जरूरत हो तो अनुभवी व्यक्ति से सलाह लें।",
    "शुक्र": "नरमी, सहयोग और आपसी सम्मान बनाए रखें।",
    "शनि": "धीरे और नियमित तरीके से आगे बढ़ें।",
    "राहु": "नई जानकारी को परखें; बिना जाँच भरोसा न करें।",
    "केतु": "फालतू उलझन छोड़कर जरूरी बात पर ध्यान दें।",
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
        text = rule["house_text"][house]
        if lead_planet:
            text += " " + PLANET_PLAIN_ADVICE[lead_planet]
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
TITHI_NAMES = ["प्रतिपदा", "द्वितीया", "तृतीया", "चतुर्थी", "पंचमी", "षष्ठी", "सप्तमी",
               "अष्टमी", "नवमी", "दशमी", "एकादशी", "द्वादशी", "त्रयोदशी", "चतुर्दशी",
               "पूर्णिमा/अमावस्या"]

def build_daily_rashifal_for_date(today: date, timezone_name: str = "Asia/Kolkata") -> dict[str, Any]:
    """Build all twelve sign reports from a 12:00 local-time transit snapshot."""
    local_noon = datetime.combine(today, time(12, 0), ZoneInfo(timezone_name))
    utc_noon = local_noon.astimezone(timezone.utc)
    jd = swe.julday(utc_noon.year, utc_noon.month, utc_noon.day,
                    utc_noon.hour + utc_noon.minute / 60 + utc_noon.second / 3600,
                    swe.GREG_CAL)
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
    sun_moon_gap = norm(moon_longitude - transit_longitudes["सूर्य"])
    tithi_number = int(sun_moon_gap // 12) + 1
    tithi_paksha_number = ((tithi_number - 1) % 15) + 1
    paksha = "शुक्ल पक्ष" if sun_moon_gap < 180 else "कृष्ण पक्ष"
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
        "tithi": {"name": TITHI_NAMES[tithi_paksha_number - 1],
                  "paksha": paksha, "number": tithi_paksha_number},
        "snapshot_time": "12:00 " + timezone_name,
        "transits": transits,
        "verification": {
            "engine": "Swiss Ephemeris",
            "primary_method": "Sidereal calculation with Lahiri ayanamsha",
            "crosscheck_method": "Tropical calculation minus extended Lahiri ayanamsha with matching flags; Ketu checked as Rahu antipode",
            "all_planets_matched": all(p["verification"]["matched"] for p in transits),
            "maximum_difference_arcseconds": round(max(verification_differences, default=0.0), 6)
        },
        "rashifal": items,
        "calculation_note": "यह सामान्य दैनिक राशिफल दिन के 12:00 बजे IST के निरयन गोचर (लाहिड़ी अयनांश) और प्रत्येक राशि से ग्रहों के भाव-स्थान पर आधारित है। ग्रहों के अंशों का उसी Swiss Ephemeris के tropical longitude और matching flags वाले extended Lahiri ayanamsha से क्रॉस-चेक किया जाता है; यह अलग खगोलीय इंजन की पुष्टि नहीं है। यह पारंपरिक ज्योतिषीय व्याख्या है, वैज्ञानिक रूप से प्रमाणित भविष्यवाणी नहीं। व्यक्तिगत फल के लिए जन्मकुंडली, दशा और जन्मस्थान सहित विस्तृत गणना आवश्यक होती है।"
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

@app.get("/api/choghadiya")
def choghadiya(latitude: float = Query(..., ge=-90, le=90),
               longitude: float = Query(..., ge=-180, le=180),
               target_date: date | None = None) -> dict[str, Any]:
    timezone_name = resolve_timezone(latitude, longitude)
    if not timezone_name:
        raise HTTPException(status_code=422, detail="लोकेशन का समय क्षेत्र नहीं मिल पाया।")
    local_day = target_date or datetime.now(ZoneInfo(timezone_name)).date()
    try:
        return build_choghadiya(local_day, latitude, longitude)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc




class NumerologyRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    birth_date: date


def _reduce_numerology_number(value: int) -> int:
    """Reduce a positive integer to a single digit using digit addition."""
    if value < 0:
        raise ValueError("Numerology values must be non-negative")
    while value > 9:
        value = sum(int(ch) for ch in str(value))
    return value


_CHALDEAN_VALUES = {
    **{letter: 1 for letter in "AIJQY"},
    **{letter: 2 for letter in "BKR"},
    **{letter: 3 for letter in "CGLS"},
    **{letter: 4 for letter in "DMT"},
    **{letter: 5 for letter in "EHNX"},
    **{letter: 6 for letter in "UVW"},
    **{letter: 7 for letter in "OZ"},
    **{letter: 8 for letter in "FP"},
}
_PYTHAGOREAN_VALUES = {
    letter: ((ord(letter) - ord("A")) % 9) + 1 for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
}


def build_numerology_report(name: str, birth_date: date) -> dict[str, Any]:
    """Return transparent date numbers and two common Latin-spelling name systems."""
    cleaned = name.strip()
    if not cleaned:
        raise ValueError("कृपया नाम भरें।")
    if any(ch.isalpha() and not ch.isascii() for ch in cleaned):
        raise ValueError("नामांक के लिए नाम की English spelling लिखें; हिंदी नाम का लिप्यंतरण अलग-अलग हो सकता है।")
    letters = re.sub(r"[^A-Za-z]", "", cleaned).upper()
    if not letters:
        raise ValueError("नाम में A-Z के अक्षर होने चाहिए।")
    day_number = _reduce_numerology_number(birth_date.day)
    date_digit_sum = sum(int(ch) for ch in birth_date.strftime("%d%m%Y"))
    destiny_number = _reduce_numerology_number(date_digit_sum)
    chaldean_total = sum(_CHALDEAN_VALUES.get(letter, 0) for letter in letters)
    pythagorean_total = sum(_PYTHAGOREAN_VALUES[letter] for letter in letters)
    return {
        "name": cleaned,
        "birth_date": birth_date.isoformat(),
        "mulank": {"number": day_number, "method": "जन्म दिन के अंकों का योग घटाकर 1–9।"},
        "bhagyank": {"number": destiny_number, "digit_sum": date_digit_sum,
                     "method": "पूरी जन्मतिथि DDMMYYYY के अंकों का योग घटाकर 1–9।"},
        "nameank": {
            "chaldean": {"compound_number": chaldean_total,
                         "root_number": _reduce_numerology_number(chaldean_total),
                         "method": "Chaldean अक्षर-मूल्य; केवल दी गई English spelling पर।"},
            "pythagorean": {"compound_number": pythagorean_total,
                            "root_number": _reduce_numerology_number(pythagorean_total),
                            "method": "Pythagorean 1–9 अक्षर-मूल्य; केवल दी गई English spelling पर।"},
        },
        "note": "अंक ज्योतिष पारंपरिक/आस्थात्मक पद्धति है, वैज्ञानिक रूप से प्रमाणित व्यक्तित्व या भविष्यवाणी नहीं। अलग पद्धतियों में गणना और master numbers के नियम बदल सकते हैं। नाम की spelling बदलने से नामांक बदल सकता है।",
    }


@app.post("/api/numerology")
def numerology(payload: NumerologyRequest) -> dict[str, Any]:
    if payload.birth_date > datetime.now(ZoneInfo("Asia/Kolkata")).date():
        raise HTTPException(status_code=422, detail="जन्म तारीख भविष्य की नहीं हो सकती।")
    try:
        return build_numerology_report(payload.name, payload.birth_date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/daily-rashifal")
def daily_rashifal(timezone_name: str = Query("Asia/Kolkata", max_length=64)) -> dict[str, Any]:
    try:
        ZoneInfo(timezone_name)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="समय क्षेत्र का IANA नाम मान्य नहीं है।") from exc
    today = datetime.now(ZoneInfo(timezone_name)).date()
    return build_daily_rashifal_for_date(today, timezone_name)


@app.get("/")
def homepage() -> FileResponse:
    return FileResponse(ROOT / "index.html")
