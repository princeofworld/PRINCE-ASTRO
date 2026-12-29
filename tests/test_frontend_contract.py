import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "index.html").read_text(encoding="utf-8")


class FrontendContractTests(unittest.TestCase):
    def test_viewport_and_mobile_breakpoint_are_present(self):
        self.assertIn('name="viewport"', HTML)
        self.assertIn("@media(max-width:760px)", HTML)
        self.assertIn(".fields{grid-template-columns:1fr}", HTML)
        self.assertIn(".grid{grid-template-columns:1fr}", HTML)

    def test_desktop_layout_uses_multi_column_grids(self):
        self.assertIn(".grid{display:grid;grid-template-columns:repeat(3,1fr)", HTML)
        self.assertIn(".fields{display:grid;grid-template-columns:1fr 1fr", HTML)

    def test_gps_is_started_by_explicit_button_click(self):
        self.assertIn('document.getElementById("refreshChoghadiya").addEventListener("click",requestCurrentLocation)', HTML)
        self.assertIn("navigator.geolocation.getCurrentPosition", HTML)

    def test_initial_choghadiya_state_does_not_prompt_for_location(self):
        start = HTML.index("function initChoghadiyaLocation()")
        end = HTML.index('document.getElementById("refreshChoghadiya")', start)
        init_function = HTML[start:end]
        self.assertIn("Tap Use My Location", init_function)
        self.assertNotIn("getCurrentPosition", init_function)

    def test_main_feature_sections_exist(self):
        for element_id in ("kundli", "matching", "choghadiya", "numerology", "rashifal"):
            self.assertIn(f'id="{element_id}"', HTML)
        for element_id in ("birthForm", "matchingForm", "numerologyForm", "refreshChoghadiya"):
            self.assertIn(f'id="{element_id}"', HTML)


if __name__ == "__main__":
    unittest.main()
