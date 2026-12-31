import unittest

import main


def sample_planets(
    sun=10.0, moon=200.0, mars=80.0, mercury=110.0,
    jupiter=140.0, venus=170.0, saturn=250.0, rahu=220.0, mars_sign_index=2,
):
    values = [
        ("सूर्य", sun, 0, 4),
        ("चंद्र", moon, 1, 2),
        ("मंगल", mars, mars_sign_index, 6),
        ("बुध", mercury, 3, 6),
        ("गुरु", jupiter, 4, 9),
        ("शुक्र", venus, 5, 9),
        ("शनि", saturn, 6, 12),
        ("राहु", rahu, 7, 3),
        ("केतु", (rahu + 180.0) % 360.0, 1, 9),
    ]
    return [
        {"name": name, "longitude": longitude, "sign_index": sign_index, "house": house}
        for name, longitude, sign_index, house in values
    ]


class DoshaRuleBoundaryTests(unittest.TestCase):
    def test_rahu_ketu_axis_accepts_wraparound_arc(self):
        self.assertTrue(main._within_node_axis(
            [355, 5, 30, 60, 90, 140, 169], 350, 170
        ))

    def test_rahu_ketu_axis_rejects_planets_split_across_both_arcs(self):
        self.assertFalse(main._within_node_axis(
            [355, 5, 30, 60, 90, 140, 200], 350, 170
        ))

    def test_grahan_indicator_includes_exact_12_degree_boundary(self):
        planets = sample_planets(sun=10, rahu=22)
        report = main.build_kundli_dosha_assessment(
            {"traditional_indicator": False, "placements": {}}, planets, 0
        )
        self.assertTrue(any(
            item["name"] == "ग्रहण योग का संभावित संकेत"
            for item in report["items"]
        ))

    def test_grahan_indicator_excludes_values_outside_12_degree_boundary(self):
        planets = sample_planets(sun=10, moon=50, rahu=22.01)
        report = main.build_kundli_dosha_assessment(
            {"traditional_indicator": False, "placements": {}}, planets, 0
        )
        self.assertFalse(any(
            item["name"] == "ग्रहण योग का संभावित संकेत"
            for item in report["items"]
        ))

    def test_vish_requires_same_sign_as_well_as_eight_degree_orb(self):
        planets = sample_planets(moon=29.0, saturn=31.0)
        planets[1]["sign_index"] = 0
        planets[6]["sign_index"] = 1
        report = main.build_kundli_dosha_assessment(
            {"traditional_indicator": False, "placements": {}}, planets, 0
        )
        self.assertFalse(any(item["name"] == "विष योग का संभावित संकेत"
                             for item in report["items"]))

    def test_vish_accepts_same_sign_conjunction_inside_eight_degree_orb(self):
        planets = sample_planets(moon=205.0, saturn=210.0)
        planets[1]["sign_index"] = planets[6]["sign_index"] = 6
        report = main.build_kundli_dosha_assessment(
            {"traditional_indicator": False, "placements": {}}, planets, 0
        )
        self.assertTrue(any(item["name"] == "विष योग का संभावित संकेत"
                            for item in report["items"]))

    def test_conjunction_indicator_includes_exact_8_degree_boundary(self):
        planets = sample_planets(jupiter=140, rahu=148)
        report = main.build_kundli_dosha_assessment(
            {"traditional_indicator": False, "placements": {}}, planets, 0
        )
        self.assertTrue(any(
            item["name"] == "गुरु-चांडाल योग"
            for item in report["items"]
        ))

    def test_conjunction_indicator_excludes_values_outside_8_degree_boundary(self):
        planets = sample_planets(jupiter=140, rahu=148.01)
        report = main.build_kundli_dosha_assessment(
            {"traditional_indicator": False, "placements": {}}, planets, 0
        )
        self.assertFalse(any(
            item["name"] == "गुरु-चांडाल योग"
            for item in report["items"]
        ))

    def test_manglik_cancellation_candidate_does_not_erase_d1_indicator(self):
        planets = sample_planets(mars=10, mars_sign_index=0)
        manglik = {
            "traditional_indicator": True,
            "placements": {"लग्न": 1, "चंद्र": 12, "शुक्र": 7},
        }
        report = main.build_kundli_dosha_assessment(manglik, planets, 0)
        item = next(x for x in report["items"] if x["name"] == "मंगल दोष")
        self.assertIn("अपनी राशि", item["reason"])
        self.assertFalse(report["navamsa_review"]["available"])
        self.assertIn("केवल D1", report["navamsa_review"]["note"])
        self.assertTrue(manglik["traditional_indicator"])


if __name__ == "__main__":
    unittest.main()
