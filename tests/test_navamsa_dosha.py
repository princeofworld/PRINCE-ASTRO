import unittest
from datetime import date, time
from unittest.mock import patch

import main


class NavamsaRegressionTests(unittest.TestCase):
    def sample_planets(self, moon_house=2, sun_longitude=10, rahu_longitude=220,
                       moon_longitude=40, saturn_longitude=200):
        values = [
            ("सूर्य", sun_longitude, 0, 4),
            ("चंद्र", moon_longitude, 1, moon_house),
            ("मंगल", 80, 2, 6),
            ("बुध", 110, 3, 6),
            ("गुरु", 140, 4, 9),
            ("शुक्र", 170, 5, 9),
            ("शनि", saturn_longitude, 6, 12),
            ("राहु", rahu_longitude, 7, 3),
            ("केतु", (rahu_longitude + 180) % 360, 1, 9),
        ]
        return [
            {"name": name, "longitude": longitude, "sign_index": sign_index, "house": house}
            for name, longitude, sign_index, house in values
        ]

    def test_kemadruma_cancellation_from_moon_in_lagna_kendra_is_reported(self):
        planets = self.sample_planets(moon_house=1)
        report = main.build_kundli_dosha_assessment(
            {"traditional_indicator": False, "placements": {}}, planets, 0
        )
        cancellation = next(
            item for item in report["items"]
            if item["name"] == "केमद्रुम दोष-भंग की प्रारंभिक जाँच"
        )
        self.assertIn("चंद्र लग्न से केंद्र में है", cancellation["reason"])

    def test_kemadruma_indicator_requires_no_selected_exception(self):
        planets = self.sample_planets(moon_house=2)
        report = main.build_kundli_dosha_assessment(
            {"traditional_indicator": False, "placements": {}}, planets, 0
        )
        self.assertTrue(any(
            item["name"] == "केमद्रुम योग का संभावित संकेत"
            for item in report["items"]
        ))

    def test_vish_and_pitru_related_indicators_are_separately_labeled(self):
        planets = self.sample_planets(
            moon_house=2, sun_longitude=10, rahu_longitude=15,
            moon_longitude=200, saturn_longitude=205
        )
        # Vish Yoga now requires both the 8° orb and the same sidereal sign.
        planets[1]["sign_index"] = planets[6]["sign_index"] = 6
        report = main.build_kundli_dosha_assessment(
            {"traditional_indicator": False, "placements": {}}, planets, 0
        )
        names = [item["name"] for item in report["items"]]
        self.assertIn("विष योग का संभावित संकेत", names)
        self.assertIn("पितृ-संबंधी पारंपरिक संकेत (निश्चित दोष नहीं)", names)

    def test_matching_response_contains_d9_comparison(self):
        adult_date = date(date.today().year - 25, 1, 1)
        male = main.KundliRequest(
            name="Person A", birth_date=adult_date, birth_time=time(8, 0),
            place="Test birthplace"
        )
        female = main.KundliRequest(
            name="Person B", birth_date=adult_date, birth_time=time(8, 0),
            place="Test birthplace"
        )
        payload = main.KundliMatchRequest(male=male, female=female)
        with patch("main.geocode_birthplace", return_value={
            "lat": "28.6139", "lon": "77.2090", "display_name": "Delhi, India"
        }):
            with patch("main.resolve_timezone", return_value="Asia/Kolkata"):
                result = main.kundli_match(payload)
        self.assertIn("navamsa_comparison", result)
        self.assertIn("seventh_house_lord", result["navamsa_comparison"]["male"])
        self.assertIn("both_have_d9_indicator", result["manglik_comparison"])

    def test_first_navamsa_starts_follow_sign_modality_sequence(self):
        # Movable starts from itself, fixed from the 9th, dual from the 5th.
        self.assertEqual(main.navamsa_sign_index(0.0), 0)       # Aries -> Aries
        self.assertEqual(main.navamsa_sign_index(30.0), 9)      # Taurus -> Capricorn
        self.assertEqual(main.navamsa_sign_index(60.0), 6)      # Gemini -> Libra
        self.assertEqual(main.navamsa_sign_index(90.0), 3)      # Cancer -> Cancer
        self.assertEqual(main.navamsa_sign_index(120.0), 0)     # Leo -> Aries

    def test_navamsa_divisions_change_sign_at_each_three_degrees_twenty_minutes(self):
        step = 30.0 / 9.0
        for part in range(9):
            self.assertEqual(
                main.navamsa_sign_index(part * step + 0.00001),
                part % 12
            )

    def test_navamsa_degree_maps_each_division_to_zero_through_thirty(self):
        self.assertAlmostEqual(main.navamsa_degree(0.0), 0.0, places=8)
        self.assertAlmostEqual(main.navamsa_degree(30.0 / 9.0), 0.0, places=8)
        self.assertAlmostEqual(main.navamsa_degree((30.0 / 9.0) * 0.5), 15.0, places=8)

    def test_d9_chart_has_twelve_whole_sign_houses_and_nine_planets(self):
        planets = [
            {"name": name, "longitude": longitude, "retrograde": False}
            for name, longitude in [
                ("सूर्य", 10), ("चंद्र", 45), ("मंगल", 80), ("बुध", 115),
                ("गुरु", 150), ("शुक्र", 185), ("शनि", 220), ("राहु", 255),
                ("केतु", 75),
            ]
        ]
        d9 = main.build_navamsa_chart(planets, 12.0)
        self.assertEqual(d9["chart"], "D9 Navamsa")
        self.assertEqual(len(d9["houses"]), 12)
        self.assertEqual(len(d9["planets"]), 9)
        self.assertIn("degree_dms", d9["ascendant"])
        self.assertEqual([h["house"] for h in d9["houses"]], list(range(1, 13)))
        self.assertEqual(d9["seventh_house"]["house"], 7)
        self.assertEqual(d9["ascendant"]["house"], 1)
        self.assertEqual(d9["moon_house"], next(p["house"] for p in d9["planets"] if p["name"] == "चंद्र"))
        self.assertTrue(d9["rahu_ketu_axis"]["opposite"])
        self.assertTrue(d9["verified"])
        self.assertEqual(d9["rahu_ketu_axis"]["separation_houses"], 7)
        self.assertEqual(
            (d9["rahu_ketu_axis"]["ketu_house"] - d9["rahu_ketu_axis"]["rahu_house"]) % 12,
            6,
        )

    def test_d9_node_axis_is_opposite_across_varied_birth_longitudes(self):
        for ascendant in (0.0, 27.3, 91.7, 179.999, 245.2, 359.999):
            planets = [
                {"name": name, "longitude": longitude, "retrograde": False}
                for name, longitude in [
                    ("सूर्य", 12.0), ("चंद्र", 73.2), ("मंगल", 121.4),
                    ("बुध", 149.8), ("गुरु", 188.0), ("शुक्र", 211.3),
                    ("शनि", 301.0), ("राहु", 359.7), ("केतु", 179.7),
                ]
            ]
            d9 = main.build_navamsa_chart(planets, ascendant)
            self.assertEqual(
                (d9["rahu_ketu_axis"]["ketu_house"] - d9["rahu_ketu_axis"]["rahu_house"]) % 12,
                6,
            )
            self.assertEqual(d9["ascendant"]["house"], 1)
            self.assertEqual(
                d9["moon_house"],
                next(p["house"] for p in d9["planets"] if p["name"] == "चंद्र"),
            )

    def test_boundary_note_is_dynamic_and_only_near_a_pada_boundary(self):
        self.assertIsNone(main.nakshatra_boundary_note(51.95))
        boundary = main.nakshatra_boundary_note(50.0)
        self.assertIsNotNone(boundary)
        self.assertAlmostEqual(boundary["longitude"], 50.0)
        self.assertIn(boundary["nakshatra"], boundary["text"])
        self.assertIn("चरण", boundary["text"])
        self.assertLessEqual(boundary["distance_to_boundary_degrees"], 0.05)

    def test_manglik_dosha_report_includes_d9_cross_check(self):
        planets = [
            {"name": "सूर्य", "longitude": 10, "sign_index": 0, "house": 1},
            {"name": "चंद्र", "longitude": 40, "sign_index": 1, "house": 2},
            {"name": "मंगल", "longitude": 0, "sign_index": 0, "house": 1},
            {"name": "बुध", "longitude": 110, "sign_index": 3, "house": 4},
            {"name": "गुरु", "longitude": 140, "sign_index": 4, "house": 5},
            {"name": "शुक्र", "longitude": 170, "sign_index": 5, "house": 6},
            {"name": "शनि", "longitude": 200, "sign_index": 6, "house": 7},
            {"name": "राहु", "longitude": 230, "sign_index": 7, "house": 8},
            {"name": "केतु", "longitude": 50, "sign_index": 1, "house": 2},
        ]
        d9 = main.build_navamsa_chart(planets, 10.0)
        manglik = main.manglik_assessment(planets, 0)
        report = main.build_kundli_dosha_assessment(manglik, planets, 0, d9)
        self.assertTrue(report["navamsa_review"]["available"])
        self.assertIn("manglik_indicator_in_d9", report["navamsa_review"])
        self.assertEqual(
            report["d9_manglik_indicator"],
            report["navamsa_review"]["manglik_indicator_in_d9"],
        )
        self.assertEqual(
            report["d9_manglik_flags"],
            report["navamsa_review"]["manglik_flags_in_d9"],
        )
        self.assertEqual(
            report["d9_manglik_indicator"],
            any(report["d9_manglik_flags"].values()),
        )
        self.assertIn("D9", report["items"][0]["reason"])
        self.assertTrue(any("D9 में गुरु" in item
                            for item in report["navamsa_review"]["manglik_cancellation_candidates"]))
        self.assertEqual(report["rule_parameters"]["conjunction_orb_degrees"], 8)
        self.assertEqual(report["rule_parameters"]["grahan_orb_degrees"], 12)


    def test_duplicate_dosha_keys_are_rendered_only_once(self):
        planets = self.sample_planets()
        with patch("main._angle_distance", return_value=1.0):
            report = main.build_kundli_dosha_assessment(
                {"traditional_indicator": False, "placements": {}}, planets, 0
            )
        names = [item["name"] for item in report["items"]]
        self.assertEqual(names.count("अंगारक योग"), 1)
        self.assertEqual(names.count("मंगल-केतु युति का संकेत"), 0)
        self.assertEqual(names.count("श्रापित योग"), 1)
        self.assertEqual(names.count("शनि-केतु युति का संकेत"), 0)

    def test_manglik_labels_name_mars_as_the_planet_being_counted(self):
        planets = self.sample_planets()
        result = main.manglik_assessment(planets, 0)
        self.assertEqual(
            set(result["placements"]),
            {
                "मंगल, लग्न से / Mars from Ascendant",
                "मंगल, चंद्र से / Mars from Moon",
                "मंगल, शुक्र से / Mars from Venus",
            },
        )
        self.assertEqual(
            result["mars_house_from_lagna"],
            result["placements"]["मंगल, लग्न से / Mars from Ascendant"],
        )

    def test_missing_or_incomplete_d9_never_creates_d9_manglik_claims(self):
        planets = self.sample_planets()
        manglik = main.manglik_assessment(planets, 0)
        report = main.build_kundli_dosha_assessment(manglik, planets, 0, None)
        item = next(x for x in report["items"] if x["name"] == "मंगल दोष")
        self.assertNotIn("D9", item["reason"])
        self.assertFalse(report["navamsa_review"]["available"])
        self.assertFalse(report["navamsa_review"]["manglik_placements"])
        self.assertFalse(any("D9 में" in x for x in report["navamsa_review"]["manglik_cancellation_candidates"]))

    def test_partial_d9_data_is_rejected_as_unavailable(self):
        planets = self.sample_planets()
        manglik = main.manglik_assessment(planets, 0)
        partial = {"ascendant": {"sign_index": 0}, "planets": [], "houses": []}
        report = main.build_kundli_dosha_assessment(manglik, planets, 0, partial)
        self.assertFalse(report["navamsa_review"]["available"])
        item = next(x for x in report["items"] if x["name"] == "मंगल दोष")
        self.assertNotIn("D9", item["reason"])

if __name__ == "__main__":
    unittest.main()
