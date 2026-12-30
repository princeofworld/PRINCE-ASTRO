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

    def test_each_birth_chart_returns_paya_from_its_own_birth_chart(self):
        report = self.calculate("A", None, date(1993, 9, 8), time(6, 30))
        paya = report["birth_paya"]
        self.assertIn(paya["metal"], {"सोना", "चाँदी", "ताँबा", "लोहा"})
        self.assertEqual(paya["moon_sign"], report["moon_sign"])
        self.assertEqual(paya["lagna_sign"], report["ascendant"]["sign"])
        self.assertIn(paya["moon_house_from_lagna"], range(1, 13))

    def test_future_birth_date_is_rejected(self):
        with self.assertRaises(Exception):
            self.calculate("A", None, date(2099, 1, 1), time(6, 30))


    def test_birthplace_display_uses_locality_district_state_without_postcode(self):
        location = {
            "display_name": "Village, 502110, Medak, Telangana, India",
            "address": {
                "village": "Village",
                "state_district": "Medak",
                "state": "Telangana",
                "postcode": "502110",
                "country": "India",
            },
        }
        self.assertEqual(
            main.format_birthplace_display(location, "Village, Medak, Telangana, India"),
            "Village, Medak, Telangana",
        )

    def test_birthplace_fallback_omits_country_and_pincode(self):
        self.assertEqual(
            main.format_birthplace_display({}, "Medak, Telangana, India, 502110"),
            "Medak, Telangana",
        )

    def test_request_id_is_echoed_for_per_request_cache_isolation(self):
        first = self.calculate("A", None, date(1993, 9, 8), time(6, 30))
        request = main.KundliRequest(
            name="A", birth_date=date(1993, 9, 8), birth_time=time(6, 30),
            place="Test birthplace", request_id="request-unique-1",
            latitude=25.73, longitude=73.60,
        )
        with patch("main.resolve_timezone", return_value="Asia/Kolkata"):
            response = main.create_kundli(request)
        with patch("main.resolve_timezone", return_value="Asia/Kolkata"):
            second_response = main.create_kundli(request)
        self.assertEqual(response["request_id"], "request-unique-1")
        self.assertNotEqual(response["cache_key"], second_response["cache_key"])
        self.assertEqual(first["planets"], response["planets"])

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
