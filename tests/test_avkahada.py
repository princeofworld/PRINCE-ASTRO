import unittest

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
