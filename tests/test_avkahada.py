import unittest
from datetime import date, time
from unittest.mock import patch

import main
from avkahada import NAKSHATRA_PADAS, naming_syllable


class AvkahadaMappingTests(unittest.TestCase):
    def test_has_27_nakshatras_and_four_padas_each(self):
        self.assertEqual(len(NAKSHATRA_PADAS), 27)
        self.assertTrue(all(len(padas) == 4 for padas in NAKSHATRA_PADAS))

    def test_known_first_and_last_syllables(self):
        self.assertEqual(naming_syllable(1, 1)["devanagari"], "चू")
        self.assertEqual(naming_syllable(27, 4)["romanized"], "Chi")

    def test_all_padas_return_both_scripts(self):
        for nakshatra in range(1, 28):
            for pada in range(1, 5):
                result = naming_syllable(nakshatra, pada)
                self.assertTrue(result["devanagari"])
                self.assertTrue(result["romanized"])

    def test_api_returns_all_four_naming_syllables_for_calculated_nakshatra(self):
        payload = main.AvkahadaRequest(
            birth_date=date(2000, 1, 1),
            birth_time=time(12, 0),
            place="Hyderabad, Telangana, India",
            latitude=17.385,
            longitude=78.4867,
            timezone_name="Asia/Kolkata",
        )
        result = main.calculate_avkahada(payload)
        all_padas = result["naming_syllables"]
        self.assertEqual([item["pada"] for item in all_padas], [1, 2, 3, 4])
        expected = [naming_syllable(result["moon"]["nakshatra"]["number"], pada)
                    for pada in range(1, 5)]
        self.assertEqual(
            [(item["devanagari"], item["romanized"]) for item in all_padas],
            [(item["devanagari"], item["romanized"]) for item in expected],
        )
        self.assertEqual(
            result["naming_syllable"],
            all_padas[result["moon"]["nakshatra"]["pada"] - 1],
        )
        self.assertEqual(len(result["rashi_naming_syllables"]), 9)
        expected_rashi = [
            naming_syllable((result["moon"]["sign_index"] * 9 + offset) // 4 + 1,
                            (result["moon"]["sign_index"] * 9 + offset) % 4 + 1)
            for offset in range(9)
        ]
        self.assertEqual(result["rashi_naming_syllables"], expected_rashi)

    def test_api_returns_moon_nakshatra_pada_and_syllable(self):
        payload = main.AvkahadaRequest(
            birth_date=date(2000, 1, 1),
            birth_time=time(12, 0),
            place="Hyderabad, Telangana, India",
            latitude=17.385,
            longitude=78.4867,
            timezone_name="Asia/Kolkata",
        )
        result = main.calculate_avkahada(payload)
        self.assertIn(result["moon"]["sign"], main.SIGNS)
        self.assertIn(result["moon"]["nakshatra"]["number"], range(1, 28))
        self.assertIn(result["moon"]["nakshatra"]["pada"], range(1, 5))
        self.assertTrue(result["naming_syllable"]["devanagari"])
        self.assertTrue(result["naming_syllable"]["romanized"])
        self.assertFalse(any("जन्म समय" in warning for warning in result["warnings"]))

    def test_avkahada_returns_fresh_request_key_and_nine_rashi_syllables(self):
        payload = main.AvkahadaRequest(
            request_id="avkahada-request-unique",
            birth_date=date(2000, 1, 1),
            birth_time=time(12, 0),
            place="Hyderabad, Telangana, India",
            latitude=17.385,
            longitude=78.4867,
            timezone_name="Asia/Kolkata",
        )
        first = main.calculate_avkahada(payload)
        second = main.calculate_avkahada(payload)
        self.assertEqual(first["request_id"], "avkahada-request-unique")
        self.assertNotEqual(first["cache_key"], second["cache_key"])
        self.assertEqual(len(first["rashi_naming_syllables"]), 9)
        self.assertEqual(first["resolved_place"], "Hyderabad, Telangana")

    def test_moon_longitude_matches_lahiri_reference_for_avkahada(self):
        # Synthetic adult reference: 1990-01-01 12:00 Asia/Kolkata = 06:30 UTC.
        payload = main.AvkahadaRequest(
            birth_date=date(1990, 1, 1),
            birth_time=time(12, 0),
            place="Hyderabad, Telangana, India",
            latitude=17.385,
            longitude=78.4867,
            timezone_name="Asia/Kolkata",
        )
        result = main.calculate_avkahada(payload)
        self.assertAlmostEqual(result["moon"]["longitude"], 306.4652949, delta=0.0002)
        self.assertEqual(result["moon"]["sign"], "कुंभ")
        self.assertEqual(result["moon"]["nakshatra"]["name"], "धनिष्ठा")
        self.assertEqual(result["moon"]["nakshatra"]["pada"], 4)
        self.assertIn(
            result["moon"]["ephemeris_source"],
            {"Swiss Ephemeris", "Swiss Ephemeris · Moshier model", "JPL"},
        )

    def test_medak_1998_birth_sample_has_rohini_pada_four_and_vu(self):
        payload = main.AvkahadaRequest(
            birth_date=date(1998, 8, 16),
            birth_time=time(18, 30),
            place="Medak, Telangana, India",
            latitude=18.045,
            longitude=78.265,
            timezone_name="Asia/Kolkata",
            time_is_approximate=True,
        )
        result = main.calculate_avkahada(payload)
        self.assertAlmostEqual(result["moon"]["longitude"], 51.95467162, delta=0.0002)
        self.assertEqual(result["moon"]["sign"], "वृषभ")
        self.assertEqual(result["moon"]["nakshatra"]["name"], "रोहिणी")
        self.assertEqual(result["moon"]["nakshatra"]["pada"], 4)
        self.assertEqual(result["naming_syllable"]["devanagari"], "वू")
        self.assertEqual([item["romanized"] for item in result["naming_syllables"]], ["O", "Va", "Vi", "Vu"])
        self.assertTrue(any("जन्म समय अनुमानित है" in warning for warning in result["warnings"]))

    def test_api_warns_when_birth_time_is_missing(self):
        payload = main.AvkahadaRequest(
            birth_date=date(2000, 1, 1),
            place="Hyderabad, Telangana, India",
            latitude=17.385,
            longitude=78.4867,
            timezone_name="Asia/Kolkata",
        )
        result = main.calculate_avkahada(payload)
        self.assertTrue(result["time_is_approximate"])
        self.assertTrue(any("जन्म समय नहीं दिया गया" in warning for warning in result["warnings"]))

    def test_api_warns_when_birth_time_is_approximate(self):
        payload = main.AvkahadaRequest(
            birth_date=date(2000, 1, 1),
            birth_time=time(12, 0),
            place="Hyderabad, Telangana, India",
            latitude=17.385,
            longitude=78.4867,
            timezone_name="Asia/Kolkata",
            time_is_approximate=True,
        )
        result = main.calculate_avkahada(payload)
        self.assertTrue(any("जन्म समय अनुमानित है" in warning for warning in result["warnings"]))


    def test_api_requires_birthplace_when_coordinates_are_not_supplied(self):
        payload = main.AvkahadaRequest(
            birth_date=date(2000, 1, 1),
            birth_time=time(12, 0),
        )
        with self.assertRaises(main.HTTPException) as context:
            main.calculate_avkahada(payload)
        self.assertEqual(context.exception.status_code, 422)

    def test_api_geocodes_village_or_city_automatically(self):
        payload = main.AvkahadaRequest(
            birth_date=date(2000, 1, 1),
            birth_time=time(12, 0),
            place="Medak, Telangana, India",
        )
        with patch.object(
            main, "geocode_birthplace",
            return_value={"lat": "18.045", "lon": "78.265", "display_name": "Medak, Telangana, India"},
        ):
            result = main.calculate_avkahada(payload)
        self.assertEqual(result["resolved_place"], "Medak, Telangana, India")
        self.assertEqual(result["timezone"], "Asia/Kolkata")
        self.assertAlmostEqual(result["coordinates"]["latitude"], 18.045)


    def test_geocoder_prefers_full_city_state_country_match(self):
        import json
        from unittest.mock import Mock

        results = [
            {
                "lat": "18.0", "lon": "78.0",
                "display_name": "Medak, India",
                "address": {"city": "Medak", "country": "India"},
            },
            {
                "lat": "18.045", "lon": "78.265",
                "display_name": "Medak, Telangana, India",
                "address": {"city": "Medak", "state": "Telangana", "country": "India"},
            },
        ]
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = json.dumps(results).encode("utf-8")
        with patch("main.urlopen", return_value=response):
            location = main.geocode_birthplace("Medak, Telangana, India")
        self.assertEqual(location["display_name"], "Medak, Telangana, India")
        self.assertEqual((location["lat"], location["lon"]), ("18.045", "78.265"))


    def test_bare_medak_city_resolves_with_open_meteo_fallback(self):
        import json
        from unittest.mock import Mock

        payload = {
            "results": [{
                "name": "Medak", "admin1": "Telangana", "country": "India",
                "latitude": 18.045, "longitude": 78.265,
                "timezone": "Asia/Kolkata",
            }]
        }
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = json.dumps(payload).encode("utf-8")
        with patch("main.urlopen", side_effect=[RuntimeError("Nominatim unavailable"),
                                                RuntimeError("Photon unavailable"),
                                                response]):
            location = main.geocode_birthplace("Medak")
        self.assertEqual(location["display_name"], "Medak, Telangana, India")
        self.assertEqual((location["lat"], location["lon"]), ("18.045", "78.265"))

    def test_geocoder_score_requires_each_requested_component(self):
        partial = {
            "display_name": "Medak, India",
            "address": {"city": "Medak", "country": "India"},
        }
        complete = {
            "display_name": "Medak, Telangana, India",
            "address": {"city": "Medak", "state": "Telangana", "country": "India"},
        }
        parts = ["medak", "telangana", "india"]
        self.assertFalse(main._geocoder_match_score(partial, parts)[0])
        self.assertTrue(main._geocoder_match_score(complete, parts)[0])

    def test_geocoder_rejects_empty_place_with_clear_message(self):
        with self.assertRaisesRegex(ValueError, "गाँव या शहर"):
            main.geocode_birthplace(" ,  ")

    def test_rejects_invalid_nakshatra_and_pada(self):
        with self.assertRaises(ValueError):
            naming_syllable(0, 1)
        with self.assertRaises(ValueError):
            naming_syllable(28, 1)
        with self.assertRaises(ValueError):
            naming_syllable(1, 0)
        with self.assertRaises(ValueError):
            naming_syllable(1, 5)


if __name__ == "__main__":
    unittest.main()
