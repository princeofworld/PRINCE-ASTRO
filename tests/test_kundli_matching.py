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
        self.assertEqual(result["placements"]["मंगल, चंद्र से / Mars from Moon"], 4)
        self.assertEqual(result["placements"]["मंगल, शुक्र से / Mars from Venus"], 8)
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

    def test_perfect_compatibility_fixture_scores_35_not_fabricated_36(self):
        # Nakshatra 5 (Mrigashira) groom and 4 (Rohini) bride,
        # both with Aries Moon: all kootas are maximal except Gana (5/6).
        result = main.ashtakoota_match(chart(5, 0), chart(4, 0))
        self.assertEqual(
            [row["score"] for row in result["kootas"]],
            [1, 2, 3, 4, 5, 5, 7, 8],
        )
        self.assertEqual(result["total"], 35)
        self.assertEqual(result["score_state"]["total"], 35)
        self.assertEqual(result["maximum"], 36)
        self.assertNotEqual(result["total"], 36)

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

    def test_yoni_uses_full_14_animal_matrix_and_enemy_pair_scores_zero(self):
        # Ashwini = Horse; Hasta = Buffalo, a traditional enemy pair.
        result = main.ashtakoota_match(chart(1, 0), chart(13, 5))
        self.assertEqual(result["kootas"][3]["score"], 0)
        self.assertEqual(result["yoni_animals"], {"male": "घोड़ा", "female": "भैंस"})

    def test_graha_maitri_uses_both_natural_friendship_directions(self):
        # Groom Gemini (Mercury), bride Cancer (Moon): friend/enemy pair.
        result = main.ashtakoota_match(chart(1, 2), chart(2, 3))
        self.assertEqual(result["kootas"][5]["score"], 2)
        self.assertEqual(result["graha_maitri_relations"],
                         {"groom_to_bride": "शत्रु", "bride_to_groom": "मित्र"})

    def test_gana_direction_changes_score_when_roles_are_swapped(self):
        deva_groom = main.ashtakoota_match(chart(1, 0), chart(2, 1))
        manushya_groom = main.ashtakoota_match(chart(2, 1), chart(1, 0))
        self.assertEqual(deva_groom["kootas"][4]["score"], 5)
        self.assertEqual(manushya_groom["kootas"][4]["score"], 4)

    def test_bhakoot_2_12_is_cancelled_by_full_tara_score(self):
        result = main.ashtakoota_match(chart(1, 0), chart(2, 1))
        self.assertTrue(result["bhakoot_dosha_present"])
        self.assertTrue(result["bhakoot_dosha_cancelled"])
        self.assertFalse(result["bhakoot_dosha"])
        self.assertIn("तारा कूट", " ".join(result["bhakoot_exception_reasons"]))

    def test_bhakoot_and_gana_remain_active_without_selected_exceptions(self):
        result = main.ashtakoota_match(chart(3, 0), chart(1, 1))
        self.assertTrue(result["bhakoot_dosha"])
        self.assertTrue(result["gana_dosha"])
        self.assertFalse(result["bhakoot_dosha_cancelled"])
        self.assertFalse(result["gana_dosha_cancelled"])

    def test_gana_dosha_is_cancelled_by_mutual_friendship_of_moon_lords(self):
        result = main.ashtakoota_match(chart(3, 0), chart(1, 4))
        self.assertTrue(result["gana_dosha_present"])
        self.assertTrue(result["gana_dosha_cancelled"])
        self.assertFalse(result["gana_dosha"])
        self.assertIn("परस्पर मित्र", " ".join(result["gana_exception_reasons"]))

    def test_nadi_exception_for_same_star_different_padas(self):
        groom = chart(1, 0)
        bride = chart(1, 0)
        groom["moon_nakshatra"]["pada"] = 1
        bride["moon_nakshatra"]["pada"] = 3
        result = main.ashtakoota_match(groom, bride)
        self.assertTrue(result["nadi_dosha_present"])
        self.assertTrue(result["nadi_dosha_cancelled"])
        self.assertFalse(result["nadi_dosha"])

    def test_nadi_exception_for_same_star_crossing_moon_sign_boundary(self):
        result = main.ashtakoota_match(chart(3, 0), chart(3, 1))
        self.assertTrue(result["nadi_dosha_present"])
        self.assertTrue(result["nadi_dosha_cancelled"])
        self.assertFalse(result["nadi_dosha"])

    def test_nadi_sequence_uses_traditional_star_groups(self):
        self.assertEqual(main._NADI, [
            "आदि","मध्य","अंत्य","अंत्य","मध्य","आदि","आदि","मध्य","अंत्य",
            "अंत्य","मध्य","आदि","आदि","मध्य","अंत्य","अंत्य","मध्य","आदि",
            "आदि","मध्य","अंत्य","अंत्य","मध्य","आदि","आदि","मध्य","अंत्य"
        ])

    def test_canonical_score_state_matches_koot_rows_and_dosha_flags(self):
        result = main.ashtakoota_match(chart(1, 0), chart(1, 0))
        state = result["score_state"]
        self.assertEqual(state["total"], result["total"])
        self.assertEqual(state["maximum"], 36)
        self.assertEqual(sum(row["score"] for row in result["kootas"]), state["total"])
        self.assertEqual(state["nadi"]["score"], 0)
        self.assertTrue(state["nadi"]["dosha_present"])
        self.assertTrue(state["nadi"]["dosha_active"])
        self.assertFalse(state["nadi"]["exception_applied"])
        self.assertNotEqual(state["total"], 36)

    def test_nadi_exception_is_explicit_without_restoring_points(self):
        groom, bride = chart(1, 0), chart(1, 0)
        groom["moon_nakshatra"]["pada"] = 1
        bride["moon_nakshatra"]["pada"] = 2
        result = main.ashtakoota_match(groom, bride)
        nadi = result["score_state"]["nadi"]
        self.assertEqual(nadi["score"], 0)
        self.assertTrue(nadi["dosha_present"])
        self.assertFalse(nadi["dosha_active"])
        self.assertTrue(nadi["exception_applied"])
        self.assertTrue(nadi["exception_reasons"])

    def test_nadi_exception_does_not_restore_the_eight_points(self):
        # Same Nadi and same Moon sign, but different Nakshatras: dosha is lifted;
        # the original zero points remain zero under this convention.
        result = main.ashtakoota_match(chart(1, 0), chart(7, 0))
        self.assertTrue(result["nadi_dosha_present"])
        self.assertTrue(result["nadi_dosha_cancelled"])
        self.assertFalse(result["nadi_dosha"])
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
