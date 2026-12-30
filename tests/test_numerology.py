import unittest
from datetime import date

from numerology import CHALDEAN_LETTER_VALUES, calculate_chaldean


class ChaldeanNumerologyTests(unittest.TestCase):
    def test_moolank_reduces_day_and_preserves_master_11_and_22(self):
        self.assertEqual(calculate_chaldean("1990-01-09", "A")["moolank"],
                         {"raw": 9, "value": 9, "master_number": False})
        self.assertEqual(calculate_chaldean("1990-01-11", "A")["moolank"],
                         {"raw": 11, "value": 11, "master_number": True})
        self.assertEqual(calculate_chaldean("1990-01-22", "A")["moolank"],
                         {"raw": 22, "value": 22, "master_number": True})

    def test_reduce_rule_reduces_master_numbers(self):
        result = calculate_chaldean("1990-01-22", "A", master_rule="reduce")
        self.assertEqual(result["moolank"]["value"], 4)
        self.assertFalse(result["moolank"]["master_number"])
        self.assertEqual(result["rules"]["master_rule"], "reduce")

    def test_bhagyank_uses_all_dob_digits(self):
        result = calculate_chaldean(date(1990, 1, 2), "A")
        self.assertEqual(result["bhagyank"]["digits"], "19900102")
        self.assertEqual(result["bhagyank"]["raw"], 22)
        self.assertEqual(result["bhagyank"]["value"], 22)
        self.assertTrue(result["bhagyank"]["master_number"])

    def test_chaldean_letter_map_is_complete_and_standard(self):
        expected = {
            "A": 1, "I": 1, "J": 1, "Q": 1, "Y": 1,
            "B": 2, "K": 2, "R": 2,
            "C": 3, "G": 3, "L": 3, "S": 3,
            "D": 4, "M": 4, "T": 4,
            "E": 5, "H": 5, "N": 5, "X": 5,
            "U": 6, "V": 6, "W": 6,
            "O": 7, "Z": 7, "F": 8, "P": 8,
        }
        self.assertEqual(CHALDEAN_LETTER_VALUES, expected)

    def test_namank_is_case_insensitive_and_strips_spaces_and_hyphens(self):
        spaced = calculate_chaldean("2000-01-01", "Prince Ummeda Ram Ji")
        compact = calculate_chaldean("2000-01-01", "princeummedaramji")
        self.assertEqual(spaced["namank"], compact["namank"])
        self.assertEqual(spaced["namank"]["normalized_name"], "PRINCEUMMEDARAMJI")

    def test_namank_strips_all_non_english_letters(self):
        result = calculate_chaldean("2000-01-01", "  A-B 12! é漢 ")
        self.assertEqual(result["namank"]["normalized_name"], "AB")
        self.assertEqual(result["namank"]["raw"], 3)

    def test_namank_exposes_compound_total_and_single_digit_reduction(self):
        result = calculate_chaldean("2000-01-01", "PPPPA")
        self.assertEqual(result["namank"]["raw"], 33)
        self.assertEqual(result["namank"]["value"], 33)
        self.assertEqual(result["namank"]["reduced_value"], 6)

    def test_empty_name_is_a_valid_zero_sum(self):
        result = calculate_chaldean("2000-01-01", " --  ")
        self.assertEqual(result["namank"]["raw"], 0)
        self.assertEqual(result["namank"]["value"], 0)
        self.assertEqual(result["namank"]["letters"], [])

    def test_metadata_is_explicit(self):
        result = calculate_chaldean("2000-01-01", "A")
        self.assertEqual(result["rules"], {
            "method": "chaldean",
            "master_rule": "preserve",
        })

    def test_invalid_dates_are_rejected(self):
        for invalid in ("2001-02-29", "2024-13-01", "01-02-2024", "", "2024-2-03"):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    calculate_chaldean(invalid, "A")

    def test_invalid_date_types_and_master_rule_are_rejected(self):
        with self.assertRaises(TypeError):
            calculate_chaldean(20240101, "A")
        with self.assertRaises(ValueError):
            calculate_chaldean("2024-01-01", "A", master_rule="sometimes")
        with self.assertRaises(TypeError):
            calculate_chaldean("2024-01-01", None)


if __name__ == "__main__":
    unittest.main()
