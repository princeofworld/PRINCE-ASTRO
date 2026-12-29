import unittest
from datetime import date, time, timezone
from unittest.mock import patch

import swisseph as swe

import main


class BirthChartAstronomyRegressionTests(unittest.TestCase):
    def test_known_lahiri_reference_positions_for_delhi_birth(self):
        # 1990-01-01 12:00 Asia/Kolkata = 06:30 UTC.
        jd = swe.julday(1990, 1, 1, 6.5, swe.GREG_CAL)
        planets, longitudes, sources = main.calculate_planet_positions(jd)
        expected = {
            "सूर्य": 256.8599181,
            "चंद्र": 306.4652949,
            "मंगल": 226.1181171,
            "बुध": 272.0144162,
            "गुरु": 71.4588522,
            "शुक्र": 282.5298808,
            "शनि": 261.9097145,
            "राहु": 294.7264138,
        }
        for name, longitude in expected.items():
            self.assertAlmostEqual(longitudes[name], longitude, delta=0.0002)
        ketu = next(p for p in planets if p["name"] == "केतु")
        rahu = next(p for p in planets if p["name"] == "राहु")
        self.assertAlmostEqual((ketu["longitude"] - rahu["longitude"]) % 360, 180.0, places=8)
        self.assertEqual(ketu["retrograde"], rahu["retrograde"])
        self.assertEqual(set(sources), set(expected))

    def test_lahiri_ayanamsha_reference(self):
        jd = swe.julday(1990, 1, 1, 6.5, swe.GREG_CAL)
        swe.set_sid_mode(swe.SIDM_LAHIRI)
        _, ayanamsha = swe.get_ayanamsa_ex_ut(jd, swe.FLG_SWIEPH | swe.FLG_SPEED)
        self.assertAlmostEqual(ayanamsha, 23.72070607, delta=0.0002)

    def test_delhi_whole_sign_ascendant_reference(self):
        jd = swe.julday(1990, 1, 1, 6.5, swe.GREG_CAL)
        swe.set_sid_mode(swe.SIDM_LAHIRI)
        cusps, angles = swe.houses_ex(jd, 28.6139, 77.2090, b"W", swe.FLG_SIDEREAL)
        self.assertAlmostEqual(angles[0], 343.9226400, delta=0.0002)
        self.assertEqual(len(cusps), 12)

    def test_local_time_zone_conversion_for_india(self):
        local, ambiguous = main.resolve_birth_datetime(
            date(1990, 1, 1), time(12, 0), "Asia/Kolkata"
        )
        self.assertFalse(ambiguous)
        self.assertEqual(local.astimezone(timezone.utc).hour, 6)
        self.assertEqual(local.astimezone(timezone.utc).minute, 30)

    def test_nonexistent_dst_wall_time_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "मौजूद नहीं"):
            main.resolve_birth_datetime(
                date(2024, 3, 10), time(2, 30), "America/New_York"
            )

    def test_repeated_dst_wall_time_is_flagged_and_resolved_consistently(self):
        local, ambiguous = main.resolve_birth_datetime(
            date(2024, 11, 3), time(1, 30), "America/New_York"
        )
        self.assertTrue(ambiguous)
        self.assertEqual(local.fold, 0)

    def test_degree_components_are_consistent(self):
        self.assertEqual(
            main.degree_components(256.8599181)["text"],
            "16° 51′ 35.71″"
        )

    def test_nakshatra_boundary_and_pada(self):
        span = 360.0 / 27.0
        self.assertEqual(main.nakshatra_info(0)["name"], "अश्विनी")
        self.assertEqual(main.nakshatra_info(span / 4)["pada"], 2)
        self.assertEqual(main.nakshatra_info(360.0)["number"], 1)


    def test_ascendant_geometry_cross_check_across_hemispheres(self):
        samples = [
            (1990, 1, 1, 6.5, 28.6139, 77.2090),
            (2000, 6, 1, 0.0, 17.3850, 78.4867),
            (2024, 4, 8, 18.25, 40.7128, -74.0060),
            (2023, 9, 15, 2.0, -33.8688, 151.2093),
            (2010, 2, 20, 12.0, 51.5074, -0.1278),
        ]
        for year, month, day, hour, lat, lon in samples:
            jd = swe.julday(year, month, day, hour, swe.GREG_CAL)
            swe.set_sid_mode(swe.SIDM_LAHIRI)
            _, ayanamsha = swe.get_ayanamsa_ex_ut(
                jd, swe.FLG_SWIEPH | swe.FLG_SPEED
            )
            _, angles = swe.houses_ex(jd, lat, lon, b"W", swe.FLG_SIDEREAL)
            checked = main.calculate_ascendant_geometric_check(
                jd, lat, lon, ayanamsha
            )
            difference = abs((checked - angles[0] + 180.0) % 360.0 - 180.0)
            self.assertLessEqual(difference, 0.02)

    def test_full_birth_chart_api_pipeline_returns_all_calculation_fields(self):
        payload = main.KundliRequest(
            name="Reference Test",
            birth_date=date(1990, 1, 1),
            birth_time=time(12, 0, 0, 123456),
            place="Delhi, India",
            gender=None,
        )
        with patch("main.geocode_birthplace", return_value={
            "lat": "28.6139", "lon": "77.2090", "display_name": "Delhi, India"
        }):
            with patch("main.resolve_timezone", return_value="Asia/Kolkata"):
                result = main.create_kundli(payload)

        self.assertEqual(result["timezone"], "Asia/Kolkata")
        self.assertEqual(result["local_utc_offset_minutes"], 330)
        self.assertIn(".123456+00:00", result["utc_datetime"])
        self.assertEqual(len(result["planets"]), 9)
        self.assertEqual(len(result["house_signs"]), 12)
        self.assertEqual(len(result["house_planets"]), 12)
        self.assertEqual(len(result["house_cusps"]), 12)
        self.assertEqual(len(result["whole_sign_house_cusps"]), 12)
        self.assertEqual(len(result["navamsa"]["planets"]), 9)
        self.assertEqual(len(result["navamsa"]["houses"]), 12)
        self.assertIn("degree_dms", result["ascendant"])
        self.assertIn("difference_degrees", result["ascendant_geometric_cross_check"])
        self.assertTrue(result["ascendant_geometric_cross_check"]["within_0_02_degree"])
        self.assertGreater(result["julian_day_tt"], result["julian_day_ut"])
        self.assertIn("planet_sources", result["ephemeris_verification"])
        self.assertEqual(result["planets"][-1]["name"], "केतु")

    def test_actual_ephemeris_backend_is_reported_from_returned_flags(self):
        self.assertEqual(main.ephemeris_source(swe.FLG_SWIEPH), "Swiss Ephemeris")
        self.assertEqual(main.ephemeris_source(swe.FLG_MOSEPH), "Swiss Ephemeris · Moshier model")
        self.assertEqual(main.ephemeris_source(swe.FLG_JPLEPH), "JPL")


if __name__ == "__main__":
    unittest.main()
