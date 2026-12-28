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
            with patch.object(main.TZ_FINDER, "timezone_at", return_value="Asia/Kolkata"):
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


if __name__ == "__main__":
    unittest.main()
