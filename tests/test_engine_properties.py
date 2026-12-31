import random
import unittest
from datetime import date, time, timezone
from zoneinfo import ZoneInfo
from unittest.mock import patch

import main


class AstrologyEnginePropertyTests(unittest.TestCase):
    """Deterministic property-style tests over chart, time and matching invariants."""

    def test_randomized_d1_and_d9_house_tables_match_planet_rows(self):
        rng = random.Random(20261231)
        for sample in range(120):
            asc = rng.random() * 360.0
            planets = []
            for name in ("सूर्य", "चंद्र", "मंगल", "बुध", "गुरु", "शुक्र", "शनि", "राहु"):
                longitude = rng.random() * 360.0
                planets.append({
                    "name": name, "longitude": longitude,
                    "retrograde": bool(rng.getrandbits(1)),
                    **main.sign_info(longitude),
                })
            rahu = next(p for p in planets if p["name"] == "राहु")
            ketu_longitude = (rahu["longitude"] + 180.0) % 360.0
            planets.append({
                "name": "केतु", "longitude": ketu_longitude,
                "retrograde": rahu["retrograde"], **main.sign_info(ketu_longitude),
            })

            lagna_sign = int(asc // 30.0)
            d1 = [{
                **p, "house": ((p["sign_index"] - lagna_sign) % 12) + 1
            } for p in planets]
            d1_houses = [{
                "house": house,
                "sign": main.SIGNS[(lagna_sign + house - 1) % 12],
                "planets": [p["name"] for p in d1 if p["house"] == house],
            } for house in range(1, 13)]
            self.assertEqual(d1_houses[0]["sign"], main.SIGNS[lagna_sign])
            for p in d1:
                self.assertEqual(p["sign"], main.SIGNS[p["sign_index"]])
                self.assertEqual(
                    d1_houses[p["house"] - 1]["sign"], p["sign"]
                )
                self.assertIn(p["name"], d1_houses[p["house"] - 1]["planets"])

            d9 = main.build_navamsa_chart(planets, asc)
            self.assertEqual(d9["ascendant"]["house"], 1)
            self.assertEqual(
                d9["ascendant"]["sign"],
                main.SIGNS[d9["ascendant"]["sign_index"]],
            )
            self.assertAlmostEqual(
                d9["ascendant"]["degree"],
                main.navamsa_degree(asc), places=6
            )
            for p in d9["planets"]:
                house = d9["houses"][p["house"] - 1]
                self.assertEqual(house["sign"], p["sign"])
                self.assertIn(p["name"], house["planets"])
                self.assertEqual(p["sign"], main.SIGNS[p["sign_index"]])
                source = next(x for x in planets if x["name"] == p["name"])
                self.assertAlmostEqual(p["degree"], main.navamsa_degree(source["longitude"]), places=6)

            d1_by_name = {p["name"]: p for p in d1}
            self.assertAlmostEqual(
                (d1_by_name["केतु"]["longitude"] -
                 d1_by_name["राहु"]["longitude"]) % 360.0,
                180.0, places=7
            )
            d9_by_name = {p["name"]: p for p in d9["planets"]}
            self.assertEqual(
                d9_by_name["राहु"]["retrograde"],
                d9_by_name["केतु"]["retrograde"],
            )
            self.assertEqual(
                (d9_by_name["केतु"]["house"] -
                 d9_by_name["राहु"]["house"]) % 12, 6
            )

    def test_d1_and_d9_boundary_longitudes_are_stable(self):
        boundaries = [0.0, 30.0, 60.0, 90.0, 120.0, 180.0, 270.0, 360.0]
        epsilon = 1e-8
        for boundary in boundaries:
            for longitude in ((boundary - epsilon) % 360.0, boundary % 360.0,
                              (boundary + epsilon) % 360.0):
                info = main.sign_info(longitude)
                self.assertEqual(info["sign_index"], int((longitude % 360.0) // 30.0))
                self.assertGreaterEqual(info["degree"], 0.0)
                self.assertLess(info["degree"], 30.0)
                self.assertEqual(
                    main.navamsa_sign_index(longitude),
                    int(main.navamsa_sign_index(longitude)),
                )
                self.assertGreaterEqual(main.navamsa_degree(longitude), 0.0)
                self.assertLess(main.navamsa_degree(longitude), 30.0)

    def test_historical_timezone_offsets_are_exact_and_round_trip(self):
        cases = [
            (date(1880, 1, 1), time(12, 0), "America/New_York"),
            (date(1900, 1, 1), time(12, 0), "Asia/Kolkata"),
            (date(1900, 1, 1), time(12, 0), "Europe/Paris"),
            (date(2024, 7, 1), time(12, 0), "America/New_York"),
            (date(2024, 1, 1), time(12, 0), "Australia/Sydney"),
            (date(2024, 1, 1), time(12, 0), "Pacific/Auckland"),
        ]
        for day, clock, zone_name in cases:
            local, ambiguous = main.resolve_birth_datetime(day, clock, zone_name)
            utc = local.astimezone(timezone.utc)
            restored = utc.astimezone(ZoneInfo(zone_name))
            self.assertEqual(restored.replace(tzinfo=None), local.replace(tzinfo=None))
            self.assertEqual(
                int(local.utcoffset().total_seconds()),
                int(restored.utcoffset().total_seconds()),
            )
            self.assertEqual(ambiguous, False)

    def test_api_exposes_exact_offset_seconds_and_d1_house_consistency(self):
        payload = main.KundliRequest(
            name="Property Case", birth_date=date(1900, 1, 1),
            birth_time=time(12, 0), place="Historical test location",
            latitude=40.7128, longitude=-74.0060,
        )
        with patch("main.resolve_timezone", return_value="America/New_York"):
            result = main.create_kundli(payload)
        local, _ = main.resolve_birth_datetime(
            payload.birth_date, payload.birth_time, "America/New_York"
        )
        self.assertEqual(
            result["local_utc_offset_seconds"],
            int(local.utcoffset().total_seconds()),
        )
        self.assertEqual(
            result["local_utc_offset_minutes"],
            int(local.utcoffset().total_seconds() // 60),
        )
        houses = {h["house"]: h for h in result["house_planets"]}
        for planet in result["planets"]:
            self.assertEqual(
                houses[planet["house"]]["sign"], planet["sign"]
            )
            self.assertIn(planet["name"], houses[planet["house"]]["planets"])
        self.assertEqual(
            result["ascendant"]["sign"],
            result["house_planets"][0]["sign"],
        )
        self.assertEqual(
            result["navamsa"]["ascendant"]["sign"],
            result["navamsa"]["houses"][0]["sign"],
        )

    def test_ashtakoota_score_and_summary_fields_are_internally_consistent(self):
        rng = random.Random(271828)
        for _ in range(150):
            def person():
                nak = rng.randint(1, 27)
                moon_sign = rng.randrange(12)
                return {
                    "moon_nakshatra": {
                        "number": nak, "name": main.NAKSHATRAS[nak - 1],
                        "pada": rng.randint(1, 4),
                    },
                    "planets": [{
                        "name": "चंद्र", "sign_index": moon_sign,
                        "nakshatra": {"pada": rng.randint(1, 4)},
                    }],
                }
            groom, bride = person(), person()
            result = main.ashtakoota_match(groom, bride)
            self.assertEqual(
                result["total"],
                round(sum(item["score"] for item in result["kootas"]), 1),
            )
            self.assertEqual(result["maximum"], 36)
            self.assertEqual(len(result["kootas"]), 8)
            self.assertEqual(
                result["yoni_animals"]["male"],
                main._YONI[groom["moon_nakshatra"]["number"] - 1],
            )
            self.assertEqual(
                result["yoni_animals"]["female"],
                main._YONI[bride["moon_nakshatra"]["number"] - 1],
            )
            gana_item = next(x for x in result["kootas"] if x["name"] == "गण / Gana")
            self.assertIn(main._GANA[groom["moon_nakshatra"]["number"] - 1], gana_item["detail"])
            self.assertIn(main._GANA[bride["moon_nakshatra"]["number"] - 1], gana_item["detail"])
            self.assertTrue(0.0 <= result["total"] <= 36.0)
            for item in result["kootas"]:
                self.assertGreaterEqual(item["score"], 0.0)
                self.assertLessEqual(item["score"], item["maximum"])


    def test_single_and_match_chart_outputs_are_identical_for_same_birth_inputs(self):
        adult = date(1990, 1, 1)
        def request(name):
            return main.KundliRequest(
                name=name, birth_date=adult, birth_time=time(12, 0),
                place="New York, USA", latitude=40.7128, longitude=-74.0060,
            )
        with patch("main.resolve_timezone", return_value="America/New_York"):
            single = main.create_kundli(request("Single"))
            matched = main.kundli_match(main.KundliMatchRequest(
                male=request("Groom"), female=request("Bride")
            ))
        pair_chart = matched["male"]
        self.assertEqual(single["utc_datetime"], pair_chart["utc_datetime"])
        self.assertEqual(single["planets"], pair_chart["planets"])
        self.assertEqual(single["house_planets"], pair_chart["house_planets"])
        self.assertEqual(single["navamsa"], pair_chart["navamsa"])
        self.assertEqual(single["manglik"], pair_chart["manglik"])
        self.assertEqual(
            single["dosha_assessment"]["d9_manglik_indicator"],
            pair_chart["dosha_assessment"]["d9_manglik_indicator"],
        )


    def test_strict_hindi_pdf_dictionary_is_complete_and_fails_closed(self):
        self.assertEqual(len(main.PDF_HINDI_RASHIS), 12)
        self.assertEqual(len(main.PDF_HINDI_PLANETS), 9)
        self.assertEqual(len(main.PDF_HINDI_NAKSHATRAS), 27)
        self.assertEqual(set(main.PDF_HINDI_PAYA.values()),
                         {"स्वर्ण", "रजत", "ताम्र", "लौह"})
        for key, expected in main.PDF_HINDI_TERMS.items():
            self.assertEqual(main.strict_hindi_pdf_term(key), expected)
        self.assertEqual(main.strict_hindi_pdf_term("TAURUS"), "वृषभ")
        for forbidden in ("आपको", "एआरआईएस", "लियो",
                          "मछली", "जब तक", "फाउंडेशन", "unknown-token"):
            with self.assertRaises(ValueError):
                main.strict_hindi_pdf_term(forbidden)

    def test_vish_yoga_requires_same_sign_and_eight_degree_orb(self):
        base = [
            ("सूर्य", 10.0, 0), ("चंद्र", 200.0, 6),
            ("मंगल", 80.0, 2), ("बुध", 110.0, 3),
            ("गुरु", 140.0, 4), ("शुक्र", 170.0, 5),
            ("शनि", 205.0, 6), ("राहु", 220.0, 7),
            ("केतु", 40.0, 1),
        ]
        def assess(moon, saturn, moon_sign, saturn_sign):
            rows = [
                {"name": name, "longitude": longitude, "sign_index": sign,
                 "house": 1}
                for name, longitude, sign in base
            ]
            by_name = {p["name"]: p for p in rows}
            by_name["चंद्र"].update(longitude=moon, sign_index=moon_sign)
            by_name["शनि"].update(longitude=saturn, sign_index=saturn_sign)
            report = main.build_kundli_dosha_assessment(
                {"traditional_indicator": False, "placements": {}}, rows, 0
            )
            return any(x["name"] == "विष योग का संभावित संकेत"
                       for x in report["items"])
        self.assertTrue(assess(200.0, 208.0, 6, 6))
        self.assertFalse(assess(200.0, 208.0001, 6, 6))
        self.assertFalse(assess(29.0, 31.0, 0, 1))


if __name__ == "__main__":
    unittest.main()
