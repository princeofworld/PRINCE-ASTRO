import json
import unittest
from unittest.mock import patch

import main


class InternationalLocationFallbackTests(unittest.TestCase):
    def setUp(self):
        with main._INTERNATIONAL_LOCATION_CACHE_LOCK:
            main._INTERNATIONAL_LOCATION_CACHE.clear()

    def test_parser_accepts_city_country_and_optional_region(self):
        self.assertEqual(main._parse_international_place("London, UK"), ("London", None, "UK"))
        self.assertEqual(
            main._parse_international_place("New York, NY, USA"),
            ("New York", "NY", "USA"),
        )

    def test_india_remains_on_existing_location_path(self):
        self.assertIsNone(main._parse_international_place("Medak, Telangana, India"))
        with patch.object(main, "urlopen") as request:
            self.assertIsNone(main.resolve_international_location("Medak, Telangana, India"))
            request.assert_not_called()

    def test_india_village_lookup_returns_district_state_and_timezone(self):
        payload = [{
            "lat": "17.8123", "lon": "78.1234", "type": "village", "class": "place",
            "importance": 0.7,
            "display_name": "Kothapalli, Medak, Telangana, India",
            "address": {
                "village": "Kothapalli", "county": "Medak",
                "state": "Telangana", "country": "India"
            }
        }]
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return json.dumps(payload).encode()
        with patch.object(main, "urlopen", return_value=Response()), \
             patch.object(main, "resolve_timezone", return_value="Asia/Kolkata"):
            result = main.resolve_tool_location("Kothapalli, India")
        self.assertEqual(result["village"], "Kothapalli")
        self.assertEqual(result["district"], "Medak")
        self.assertEqual(result["state"], "Telangana")
        self.assertEqual(result["timezone"], "Asia/Kolkata")
        self.assertAlmostEqual(result["latitude"], 17.8123)

    def test_non_india_result_requires_city_country_and_iana_timezone(self):
        payload = [{
            "lat": "51.5072", "lon": "-0.1276", "name": "London",
            "type": "city", "importance": 0.9,
            "address": {"city": "London", "state": "England", "country": "United Kingdom"},
        }]
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return json.dumps(payload).encode()
        with patch.object(main, "urlopen", return_value=Response()) as request, \
             patch.object(main, "resolve_timezone", return_value="Europe/London"):
            result = main.resolve_international_location("London, England, United Kingdom")
        self.assertEqual(result["timezone"], "Europe/London")
        self.assertEqual(result["latitude"], 51.5072)
        self.assertEqual(request.call_args.kwargs["timeout"], 6)

    def test_positive_result_is_cached(self):
        payload = [{
            "lat": "40.7128", "lon": "-74.0060", "name": "New York",
            "type": "city", "importance": 0.8,
            "address": {"city": "New York", "state": "New York", "country": "United States"},
        }]
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return json.dumps(payload).encode()
        with patch.object(main, "urlopen", return_value=Response()) as request, \
             patch.object(main, "resolve_timezone", return_value="America/New_York"):
            first = main.resolve_international_location("New York, New York, United States")
            second = main.resolve_international_location("New York, New York, United States")
        self.assertEqual(first, second)
        request.assert_called_once()


if __name__ == "__main__":
    unittest.main()
