import unittest

import main


class NavamsaRegressionTests(unittest.TestCase):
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
        self.assertEqual([h["house"] for h in d9["houses"]], list(range(1, 13)))
        self.assertEqual(d9["seventh_house"]["house"], 7)

    def test_manglik_dosha_report_includes_d9_cross_check(self):
        planets = [
            {"name": "सूर्य", "longitude": 10, "sign_index": 0, "house": 1},
            {"name": "चंद्र", "longitude": 40, "sign_index": 1, "house": 2},
            {"name": "मंगल", "longitude": 80, "sign_index": 2, "house": 3},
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
        self.assertIn("D9", report["items"][0]["reason"])


if __name__ == "__main__":
    unittest.main()
