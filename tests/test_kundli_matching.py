import unittest
from datetime import date, timedelta
from fastapi import HTTPException

import main


def chart(nakshatra_number, moon_sign_index):
    return {
        "moon_nakshatra": {
            "number": nakshatra_number,
            "name": main.NAKSHATRAS[nakshatra_number - 1],
        },
        "planets": [
            {"name": "चंद्र", "sign_index": moon_sign_index},
        ],
    }


class AshtakootaRegressionTests(unittest.TestCase):
    def test_manglik_screening_checks_lagna_moon_and_venus_houses(self):
        planets = [
            {"name": "मंगल", "sign_index": 3},
            {"name": "चंद्र", "sign_index": 0},
            {"name": "शुक्र", "sign_index": 8},
        ]
        result = main.manglik_assessment(planets, 0)
        self.assertEqual(result["mars_house_from_lagna"], 4)
        self.assertEqual(result["placements"]["चंद्र / Moon"], 4)
        self.assertEqual(result["placements"]["शुक्र / Venus"], 8)
        self.assertTrue(result["traditional_indicator"])

    def test_manglik_screening_can_report_no_traditional_position(self):
        planets = [
            {"name": "मंगल", "sign_index": 5},
            {"name": "चंद्र", "sign_index": 0},
            {"name": "शुक्र", "sign_index": 1},
        ]
        result = main.manglik_assessment(planets, 0)
        self.assertEqual(result["mars_house_from_lagna"], 6)
        self.assertFalse(result["traditional_indicator"])

    def test_gana_table_has_correct_27_nakshatra_sequence(self):
        expected = [
            "देव", "मनुष्य", "राक्षस", "मनुष्य", "देव", "मनुष्य",
            "देव", "देव", "राक्षस", "राक्षस", "मनुष्य", "मनुष्य",
            "देव", "राक्षस", "देव", "राक्षस", "देव", "राक्षस",
            "राक्षस", "मनुष्य", "मनुष्य", "देव", "राक्षस", "राक्षस",
            "मनुष्य", "मनुष्य", "देव",
        ]
        self.assertEqual(main._GANA, expected)
        self.assertEqual(len(main._GANA), 27)

    def test_eight_kootas_and_maximum_total_are_consistent(self):
        result = main.ashtakoota_match(chart(1, 0), chart(2, 1))
        self.assertEqual(len(result["kootas"]), 8)
        self.assertEqual(sum(item["maximum"] for item in result["kootas"]), 36)
        self.assertEqual(result["maximum"], 36)
        self.assertAlmostEqual(
            result["total"],
            round(sum(item["score"] for item in result["kootas"]), 1),
        )
        for item in result["kootas"]:
            self.assertGreaterEqual(item["score"], 0)
            self.assertLessEqual(item["score"], item["maximum"])

    def test_same_nakshatra_flags_nadi_and_same_moon_sign_is_not_bhakoot_dosha(self):
        result = main.ashtakoota_match(chart(1, 0), chart(1, 0))
        self.assertTrue(result["nadi_dosha"])
        self.assertFalse(result["bhakoot_dosha"])
        self.assertEqual(result["kootas"][6]["score"], 7)
        self.assertEqual(result["kootas"][7]["score"], 0)

    def test_18_plus_age_gate_rejects_minor_birth_dates(self):
        today = date.today()
        minor_birth = today - timedelta(days=17 * 365)
        self.assertFalse(main._adult_on(minor_birth, today))
        adult_birth = date(today.year - 18, today.month, today.day)
        self.assertTrue(main._adult_on(adult_birth, today))

    def test_api_rejects_matching_when_either_person_is_under_18(self):
        today = date.today()
        adult = main.KundliRequest(
            name="Adult", birth_date=date(today.year - 25, 1, 1),
            birth_time=main.time(8, 0), place="Hyderabad, India"
        )
        minor = main.KundliRequest(
            name="Minor", birth_date=today - timedelta(days=17 * 365),
            birth_time=main.time(8, 0), place="Hyderabad, India"
        )
        with self.assertRaises(HTTPException) as caught:
            main.kundli_match(main.KundliMatchRequest(male=adult, female=minor))
        self.assertEqual(caught.exception.status_code, 422)


if __name__ == "__main__":
    unittest.main()
