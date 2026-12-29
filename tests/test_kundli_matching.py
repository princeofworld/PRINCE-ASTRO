import unittest
from datetime import date, timedelta
from fastapi import HTTPException

import main


def chart(nakshatra_number, moon_sign_index):
    return {
        "moon_nakshatra": {
            "number": nakshatra_number,
            "name": main.NAKSHATRAS[nakshatra_number - 1],
            "pada": 1,
        },
        "planets": [
            {"name": "चंद्र", "sign_index": moon_sign_index,
             "longitude": moon_sign_index * 30.0},
        ],
    }


class AshtakootaRegressionTests(unittest.TestCase):
    def test_manglik_screening_checks_lagna_moon_and_venus_houses(self):
        planets = [
            {"name": "मंगल", "sign_index": 3},
            {"name": "चंद्र", "sign_index": 0},
            {"name": "शुक्र", "sign_index": 8},
            {"name": "गुरु", "sign_index": 4},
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
            {"name": "गुरु", "sign_index": 4},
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


    def test_yoni_matrix_has_fourteen_animals_is_symmetric_and_bounds_scores(self):
        self.assertEqual(len(main._YONI_ORDER), 14)
        self.assertEqual(len(main._YONI_MATRIX), 14)
        for i, row in enumerate(main._YONI_MATRIX):
            self.assertEqual(len(row), 14)
            self.assertEqual(row[i], 4)
            for j, score in enumerate(row):
                self.assertEqual(score, main._YONI_MATRIX[j][i])
                self.assertIn(score, {0, 1, 2, 3, 4})
        self.assertEqual(main._YONI_MATRIX[0][1], 0)  # Horse–buffalo
        self.assertEqual(main._YONI_MATRIX[3][2], 0)  # Elephant–lion

    def test_yoni_enemy_pair_is_reported_as_yoni_dosha(self):
        result = main.ashtakoota_match(chart(1, 0), chart(13, 0))
        self.assertEqual(result["kootas"][3]["score"], 0)
        self.assertTrue(result["yoni_dosha"])
        self.assertTrue(any(x["name"] == "योनि दोष का पारंपरिक संकेत"
                            for x in result["dosha_findings"]))

    def test_vashya_uses_directional_bride_groom_table(self):
        self.assertEqual(main._VASHYA_MATRIX[4][1], 0.0)  # Keeta bride, Manava groom
        self.assertEqual(main._VASHYA_MATRIX[1][4], 1.0)  # Manava bride, Keeta groom

    def test_vashya_splits_sagittarius_and_capricorn_at_fifteen_degrees(self):
        self.assertEqual(main._vashya_group(8, 254.999), "मानव")
        self.assertEqual(main._vashya_group(8, 255.0), "चतुष्पद")
        self.assertEqual(main._vashya_group(9, 284.999), "चतुष्पद")
        self.assertEqual(main._vashya_group(9, 285.0), "जलचर")


    def test_nadi_exception_same_sign_different_nakshatra(self):
        male = chart(3, 1)
        female = chart(4, 1)
        reasons = main._nadi_cancellation_reasons(male, female)
        self.assertTrue(any("चंद्र राशियाँ समान" in x for x in reasons))

    def test_nadi_exception_same_nakshatra_different_sign(self):
        male = chart(3, 0)
        female = chart(3, 1)
        reasons = main._nadi_cancellation_reasons(male, female)
        self.assertTrue(any("चंद्र राशियाँ अलग" in x for x in reasons))

    def test_nadi_different_pada_exception_is_applied_as_fallback(self):
        male, female = chart(1, 0), chart(1, 0)
        male["moon_nakshatra"]["pada"] = 1
        female["moon_nakshatra"]["pada"] = 2
        self.assertTrue(main._nadi_cancellation_reasons(male, female))
        female["moon_nakshatra"]["pada"] = 4
        self.assertTrue(main._nadi_cancellation_reasons(male, female))

    def test_manglik_reports_jupiter_and_own_sign_mitigation_candidates(self):
        planets = [
            {"name": "मंगल", "sign_index": 0},
            {"name": "चंद्र", "sign_index": 0},
            {"name": "शुक्र", "sign_index": 2},
            {"name": "गुरु", "sign_index": 8},
        ]
        result = main.manglik_assessment(planets, 0)
        self.assertTrue(result["traditional_indicator"])
        self.assertTrue(any("अपनी राशि" in x for x in result["mitigation_candidates"]))
        self.assertTrue(any("गुरु की युति" in x for x in result["mitigation_candidates"]))

    def test_parashari_aspect_sign_rules(self):
        self.assertTrue(main._parashari_aspects_sign("गुरु", 5))
        self.assertTrue(main._parashari_aspects_sign("मंगल", 8))
        self.assertTrue(main._parashari_aspects_sign("शनि", 10))
        self.assertFalse(main._parashari_aspects_sign("शुक्र", 5))


    def test_nadi_exception_is_explained_and_adjusted_total_is_separate(self):
        result = main.ashtakoota_match(chart(3, 1), chart(4, 1))
        self.assertTrue(result["nadi_dosha"])
        self.assertTrue(result["nadi_cancelled"])
        self.assertEqual(result["kootas"][7]["score"], 0)
        self.assertEqual(result["adjusted_total"], result["total"])
        self.assertTrue(result["cancellation_checks"]["nadi"]["reasons"])

    def test_bhakoot_same_sign_lord_exception_is_reported(self):
        result = main.ashtakoota_match(chart(1, 0), chart(3, 7))
        self.assertTrue(result["bhakoot_dosha"])
        self.assertTrue(result["bhakoot_cancelled"])
        self.assertEqual(result["kootas"][6]["score"], 0)
        self.assertEqual(result["adjusted_total"], result["total"])
        self.assertTrue(result["cancellation_checks"]["bhakoot"]["reasons"])


    def test_bhakoot_dosha_pairs_are_detected_in_both_directions(self):
        for first, second in [(0, 1), (1, 0), (0, 4), (4, 0), (0, 7), (7, 0)]:
            with self.subTest(first=first, second=second):
                result = main.ashtakoota_match(chart(1, first), chart(2, second))
                self.assertTrue(result["bhakoot_dosha"])


    def test_nadi_sequence_uses_classical_six_star_zigzag(self):
        expected = [
            "आदि", "मध्य", "अंत्य", "अंत्य", "मध्य", "आदि",
            "आदि", "मध्य", "अंत्य", "अंत्य", "मध्य", "आदि",
            "आदि", "मध्य", "अंत्य", "अंत्य", "मध्य", "आदि",
            "आदि", "मध्य", "अंत्य", "अंत्य", "मध्य", "आदि",
            "आदि", "मध्य", "अंत्य",
        ]
        self.assertEqual(main._NADI, expected)

    def test_bhakoot_same_lord_does_not_cancel_when_nadi_dosha_stands(self):
        result = main.ashtakoota_match(chart(1, 0), chart(7, 7))
        self.assertTrue(result["nadi_dosha"])
        self.assertFalse(result["nadi_cancelled"])
        self.assertTrue(result["bhakoot_dosha"])
        self.assertFalse(result["bhakoot_cancelled"])

    def test_gana_and_maitri_use_directional_reference_tables(self):
        self.assertEqual(main._GANA_SCORE["मनुष्य"]["देव"], 5.0)
        self.assertEqual(main._GANA_SCORE["देव"]["मनुष्य"], 4.0)
        self.assertEqual(main._GANA_SCORE["देव"]["राक्षस"], 2.0)
        self.assertEqual(main._GANA_SCORE["राक्षस"]["देव"], 0.0)
        self.assertEqual(main._MAITRI_SCORE["मंगल"]["गुरु"], 5.0)
        self.assertEqual(main._MAITRI_SCORE["गुरु"]["मंगल"], 5.0)
        self.assertEqual(main._MAITRI_SCORE["चंद्र"]["शुक्र"], 0.5)
        self.assertEqual(main._MAITRI_SCORE["चंद्र"]["शनि"], 0.5)


    def test_manglik_second_house_gemini_regional_mitigation_is_reported(self):
        planets = [
            {"name": "मंगल", "sign_index": 2},
            {"name": "चंद्र", "sign_index": 1},
            {"name": "शुक्र", "sign_index": 5},
            {"name": "गुरु", "sign_index": 8},
        ]
        result = main.manglik_assessment(planets, 1)
        self.assertEqual(result["mars_house_from_lagna"], 2)
        self.assertTrue(any("दूसरे भाव में मिथुन/कन्या" in x
                            for x in result["mitigation_candidates"]))


if __name__ == "__main__":
    unittest.main()
