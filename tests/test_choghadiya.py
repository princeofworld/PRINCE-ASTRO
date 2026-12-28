import unittest
from datetime import date, datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

import main


class ChoghadiyaRegressionTests(unittest.TestCase):
    def test_day_and_night_each_have_eight_contiguous_periods(self):
        local_date = date(2026, 12, 28)
        sunrise = datetime(2026, 12, 28, 6, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
        sunset = datetime(2026, 12, 28, 18, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
        next_sunrise = datetime(2026, 12, 29, 6, 0, tzinfo=ZoneInfo("Asia/Kolkata"))

        with patch("main._local_julian_day", side_effect=[2450000.0, 2450001.0]), \
             patch("main._sun_event", side_effect=[2450000.25, 2450000.75, 2450001.25]), \
             patch("main._jd_to_local", side_effect=[sunrise, sunset, next_sunrise]):
            report = main.build_choghadiya(local_date, 17.385, 78.486)

        self.assertEqual(report["date"], local_date.isoformat())
        self.assertEqual(report["timezone"], "Asia/Kolkata")
        self.assertEqual(len(report["day"]), 8)
        self.assertEqual(len(report["night"]), 8)

        for periods, expected_start, expected_end in (
            (report["day"], sunrise, sunset),
            (report["night"], sunset, next_sunrise),
        ):
            self.assertEqual(periods[0]["start"], expected_start.isoformat())
            self.assertEqual(periods[-1]["end"], expected_end.isoformat())
            for current, following in zip(periods, periods[1:]):
                self.assertEqual(current["end"], following["start"])
            self.assertTrue(all(item["name"] in main.CHOGHADIYA_NAMES.values()
                                for item in periods))

    def test_each_period_is_one_eighth_of_its_solar_interval(self):
        local_date = date(2026, 12, 28)
        sunrise = datetime(2026, 12, 28, 6, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
        sunset = datetime(2026, 12, 28, 18, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
        next_sunrise = datetime(2026, 12, 29, 6, 0, tzinfo=ZoneInfo("Asia/Kolkata"))

        with patch("main._local_julian_day", side_effect=[2450000.0, 2450001.0]), \
             patch("main._sun_event", side_effect=[2450000.25, 2450000.75, 2450001.25]), \
             patch("main._jd_to_local", side_effect=[sunrise, sunset, next_sunrise]):
            report = main.build_choghadiya(local_date, 17.385, 78.486)

        for periods in (report["day"], report["night"]):
            durations = [
                (datetime.fromisoformat(item["end"]) -
                 datetime.fromisoformat(item["start"])).total_seconds()
                for item in periods
            ]
            self.assertEqual(len(set(durations)), 1)


if __name__ == "__main__":
    unittest.main()
