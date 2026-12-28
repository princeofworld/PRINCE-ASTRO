import unittest
from datetime import date

import main


class NumerologyRegressionTests(unittest.TestCase):
    def test_mulank_uses_day_of_month(self):
        result = main.build_numerology_report("Prakash Choudhary", date(1993, 9, 8))
        self.assertEqual(result["mulank"]["number"], 8)

    def test_bhagyank_uses_all_birth_date_digits(self):
        result = main.build_numerology_report("Prakash Choudhary", date(1993, 9, 8))
        self.assertEqual(result["bhagyank"]["digit_sum"], 39)
        self.assertEqual(result["bhagyank"]["number"], 3)

    def test_name_numbers_return_both_named_systems(self):
        result = main.build_numerology_report("PRINCE", date(1993, 9, 8))
        self.assertIn("chaldean", result["nameank"])
        self.assertIn("pythagorean", result["nameank"])
        for system in result["nameank"].values():
            self.assertGreater(system["compound_number"], 0)
            self.assertGreaterEqual(system["root_number"], 1)
            self.assertLessEqual(system["root_number"], 9)

    def test_name_spelling_is_explicit_and_non_latin_is_rejected(self):
        with self.assertRaises(ValueError):
            main.build_numerology_report("प्रकाश", date(1993, 9, 8))

    def test_empty_name_is_rejected(self):
        with self.assertRaises(ValueError):
            main.build_numerology_report("   ", date(1993, 9, 8))

    def test_digit_reduction(self):
        self.assertEqual(main._reduce_numerology_number(39), 3)
        self.assertEqual(main._reduce_numerology_number(10), 1)
        self.assertEqual(main._reduce_numerology_number(8), 8)


if __name__ == "__main__":
    unittest.main()
