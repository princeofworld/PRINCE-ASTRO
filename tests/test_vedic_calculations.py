import unittest
from datetime import datetime, timezone

import main


class NavamsaRegressionTests(unittest.TestCase):
    def test_movable_sign_starts_navamsa_from_same_sign(self):
        self.assertEqual(main.navamsa_info(0.1)["sign"], "मेष")
        self.assertEqual(main.navamsa_info(3.4)["sign"], "वृषभ")

    def test_fixed_sign_starts_from_ninth_sign(self):
        self.assertEqual(main.navamsa_info(30.1)["sign"], "मकर")

    def test_dual_sign_starts_from_fifth_sign(self):
        self.assertEqual(main.navamsa_info(60.1)["sign"], "तुला")

    def test_last_longitude_stays_inside_valid_sign_and_navamsa(self):
        result = main.navamsa_info(359.999999)
        self.assertIn(result["sign"], main.SIGNS)
        self.assertGreaterEqual(result["navamsa_number_in_sign"], 1)
        self.assertLessEqual(result["navamsa_number_in_sign"], 9)
        self.assertGreaterEqual(result["degree"], 0)
        self.assertLess(result["degree"], 30)


class VimshottariRegressionTests(unittest.TestCase):
    def test_birth_period_starts_at_birth_and_has_remaining_balance(self):
        birth = datetime(1993, 9, 8, 1, 0, tzinfo=timezone.utc)
        report = main.build_vimshottari_dasha(45.0, birth)
        self.assertEqual(report["periods"][0]["start"], birth.isoformat())
        self.assertGreater(report["balance_at_birth_years"], 0)
        self.assertLessEqual(report["balance_at_birth_years"], 20)

    def test_nine_periods_follow_nine_lord_sequence(self):
        birth = datetime(2000, 1, 1, tzinfo=timezone.utc)
        report = main.build_vimshottari_dasha(0.0, birth)
        self.assertEqual(len(report["periods"]), 9)
        self.assertEqual([p["lord"] for p in report["periods"]],
                         [lord for lord, _ in main.VIMSHOTTARI_SEQUENCE])

    def test_periods_are_contiguous(self):
        birth = datetime(2020, 5, 4, 12, 30, tzinfo=timezone.utc)
        periods = main.build_vimshottari_dasha(123.456, birth)["periods"]
        for current, following in zip(periods, periods[1:]):
            self.assertEqual(current["end"], following["start"])


    def test_lahiri_ayanamsha_matches_published_swiss_ephemeris_reference(self):
        swe = main.swe
        swe.set_sid_mode(swe.SIDM_LAHIRI)
        jd_ut = swe.julday(2019, 3, 22, 0.0, swe.GREG_CAL)
        _, ayanamsha = swe.get_ayanamsa_ex_ut(
            jd_ut, swe.FLG_SWIEPH | swe.FLG_SPEED
        )
        published_degrees = 24 + 7 / 60 + 16.2053 / 3600
        self.assertAlmostEqual(ayanamsha, published_degrees, delta=0.0001)


if __name__ == "__main__":
    unittest.main()
