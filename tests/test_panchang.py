import unittest
from datetime import date, datetime, timedelta

import main


class PanchangRegressionTests(unittest.TestCase):
    def test_sunrise_panchang_contains_all_five_limbs_and_end_times(self):
        report = main.build_panchang(date(2026, 12, 29), 28.6139, 77.2090)
        self.assertEqual(report["date"], "2026-12-29")
        self.assertEqual(report["timezone"], "Asia/Kolkata")
        self.assertEqual(report["calculated_at"], "स्थानीय सूर्योदय")
        self.assertTrue(report["sunrise"])
        self.assertTrue(report["sunset"])
        self.assertIn(report["tithi"]["name"], main.TITHI_NAMES)
        self.assertIn(report["paksha"] if "paksha" in report else report["tithi"]["paksha"],
                      {"शुक्ल पक्ष", "कृष्ण पक्ष"})
        self.assertIn(report["nakshatra"]["name"], main.NAKSHATRAS)
        self.assertIn(report["yoga"]["name"], main.PANCHANG_YOGA_NAMES)
        self.assertTrue(report["karana"]["name"])
        sunrise = datetime.fromisoformat(report["sunrise"])
        for key in ("tithi", "nakshatra", "yoga", "karana"):
            end = datetime.fromisoformat(report[key]["ends_at"])
            self.assertGreater(end, sunrise)
            self.assertLess(end, sunrise + timedelta(hours=48))

    def test_location_cache_key_is_scoped_to_rounded_coordinates_and_local_date(self):
        base = main._tool_location_cache_key(23.0225, 72.5714, date(2026, 12, 30))
        same_rounded = main._tool_location_cache_key(23.02251, 72.57139, date(2026, 12, 30))
        other_city = main._tool_location_cache_key(23.2599, 77.4126, date(2026, 12, 30))
        other_date = main._tool_location_cache_key(23.0225, 72.5714, date(2026, 12, 31))
        self.assertEqual(base, same_rounded)
        self.assertNotEqual(base, other_city)
        self.assertNotEqual(base, other_date)

    def test_tithi_full_moon_and_new_moon_names_match_their_paksha(self):
        full_moon = main.calculate_tithi(0.0, 168.0)
        new_moon = main.calculate_tithi(0.0, 348.0)
        self.assertEqual((full_moon["paksha"], full_moon["name"]), ("शुक्ल पक्ष", "पूर्णिमा"))
        self.assertEqual((new_moon["paksha"], new_moon["name"]), ("कृष्ण पक्ष", "अमावस्या"))
        self.assertNotIn("/", full_moon["name"] + new_moon["name"])

    def test_panchang_yoga_and_karana_tables_have_expected_lengths(self):
        self.assertEqual(len(main.PANCHANG_YOGA_NAMES), 27)
        self.assertEqual(len(main.KARANA_MOVABLE_NAMES), 7)
        self.assertEqual(len(main.KARANA_FIXED_NAMES), 3)


if __name__ == "__main__":
    unittest.main()
