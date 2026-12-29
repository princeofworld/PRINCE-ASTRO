import json
import unittest
from datetime import date, time
from unittest.mock import patch

import main


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class KundliInputIsolationTests(unittest.TestCase):
    def calculate(self, name, gender, birth_date, birth_time, lat=25.73, lon=73.60):
        place_result = [{
            "lat": str(lat),
            "lon": str(lon),
            "display_name": "Test birthplace, India"
        }]
        payload = main.KundliRequest(
            name=name,
            gender=gender,
            birth_date=birth_date,
            birth_time=birth_time,
            place="Test birthplace"
        )
        with patch("main.urlopen", return_value=FakeResponse(place_result)):
            with patch("main.resolve_timezone", return_value="Asia/Kolkata"):
                return main.create_kundli(payload)

    def test_name_and_gender_do_not_change_astronomical_positions(self):
        first = self.calculate("Person One", "पुरुष", date(1993, 9, 8), time(6, 30))
        second = self.calculate("Person Two", "महिला", date(1993, 9, 8), time(6, 30))
        self.assertEqual(first["planets"], second["planets"])
        self.assertEqual(first["ascendant"], second["ascendant"])
        self.assertNotEqual(first["name"], second["name"])
        self.assertNotEqual(first["gender"], second["gender"])

    def test_birth_date_changes_planetary_positions(self):
        first = self.calculate("A", None, date(1993, 9, 8), time(6, 30))
        second = self.calculate("A", None, date(1994, 9, 8), time(6, 30))
        self.assertNotEqual(first["planets"], second["planets"])

    def test_birth_time_changes_ascendant(self):
        first = self.calculate("A", None, date(1993, 9, 8), time(6, 30))
        second = self.calculate("A", None, date(1993, 9, 8), time(8, 30))
        self.assertNotEqual(first["ascendant"], second["ascendant"])

    def test_birthplace_changes_coordinates_and_ascendant(self):
        first = self.calculate("A", None, date(1993, 9, 8), time(6, 30), 25.73, 73.60)
        second = self.calculate("A", None, date(1993, 9, 8), time(6, 30), 28.61, 77.20)
        self.assertNotEqual(first["resolved_coordinates"], second["resolved_coordinates"])
        self.assertNotEqual(first["ascendant"], second["ascendant"])

    def test_future_birth_date_is_rejected(self):
        with self.assertRaises(Exception):
            self.calculate("A", None, date(2099, 1, 1), time(6, 30))


    def test_chart_returns_all_twelve_houses_cusps_and_nine_planets(self):
        result = self.calculate("A", None, date(1993, 9, 8), time(6, 30))
        self.assertEqual(len(result["house_signs"]), 12)
        self.assertEqual(len(result["house_planets"]), 12)
        self.assertEqual(len(result["house_cusps"]), 12)
        self.assertEqual(len(result["planets"]), 9)
        self.assertTrue(all("longitude" in planet and "nakshatra" in planet
                            and "house" in planet for planet in result["planets"]))
        self.assertGreater(result["ayanamsha_degrees"], 20)
        self.assertLess(result["ayanamsha_degrees"], 30)
        self.assertEqual(result["timezone"], "Asia/Kolkata")
        self.assertTrue(result["utc_datetime"].endswith("01:00:00+00:00"))

    def test_timezonefinder_resolves_india_and_dst_regions(self):
        self.assertEqual(main.resolve_timezone(17.385, 78.486), "Asia/Kolkata")
        self.assertEqual(main.resolve_timezone(40.7128, -74.0060), "America/New_York")


if __name__ == "__main__":
    unittest.main()


class DailyRashifalRegressionTests(unittest.TestCase):
    def test_all_twelve_signs_are_returned_for_fixed_date(self):
        report = main.build_daily_rashifal_for_date(date(2026, 12, 28))
        self.assertEqual(report["date"], "2026-12-28")
        self.assertEqual([item["sign"] for item in report["rashifal"]], main.SIGNS)
        self.assertEqual(report["snapshot_time"], "12:00 Asia/Kolkata")
        self.assertEqual(len(report["transits"]), 9)

    def test_house_positions_and_aspects_are_complete_for_all_signs(self):
        report = main.build_daily_rashifal_for_date(date(2026, 12, 28))
        for item in report["rashifal"]:
            self.assertEqual(set(item["planet_houses"]), {name for name, _ in main.PLANETS} | {"केतु"})
            self.assertEqual(set(item["aspects"]), {str(h) for h in range(1, 13)})
            self.assertTrue(all(1 <= house <= 12 for house in item["planet_houses"].values()))

    def test_makara_report_house_positions_for_known_transits(self):
        report = main.build_daily_rashifal_for_date(date(2026, 12, 28))
        item = next(x for x in report["rashifal"] if x["sign"] == "मकर")
        expected = {"सूर्य": 12, "चंद्र": 8, "मंगल": 8, "बुध": 12, "गुरु": 8,
                    "शुक्र": 10, "शनि": 3, "राहु": 1, "केतु": 7}
        self.assertEqual(item["planet_houses"], expected)

    def test_crosscheck_is_transparent_and_all_planets_are_reported(self):
        report = main.build_daily_rashifal_for_date(date(2026, 12, 28))
        self.assertEqual(len(report["transits"]), 9)
        self.assertIn("अलग खगोलीय इंजन", report["calculation_note"])
        self.assertIn("verification", report["transits"][0])

    def test_daily_snapshot_uses_requested_local_timezone(self):
        report = main.build_daily_rashifal_for_date(date(2026, 12, 28), "America/New_York")
        self.assertEqual(report["snapshot_time"], "12:00 America/New_York")

    def test_daily_endpoint_rejects_unknown_timezone(self):
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as caught:
            main.daily_rashifal("Not/A_Timezone")
        self.assertEqual(caught.exception.status_code, 422)
