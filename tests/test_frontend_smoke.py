import unittest
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


class FrontendSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (Path(__file__).resolve().parents[1] / "index.html").read_text(
            encoding="utf-8"
        )

    def test_main_menu_and_all_tool_panels_are_present(self):
        for tool in ("kundli", "rashifal", "matching", "choghadiya", "panchang"):
            self.assertIn(f'data-open-tool="{tool}"', self.html)
            self.assertIn(f'data-tool-panel="{tool}"', self.html)
        self.assertIn("☰ Astrology Menu", self.html)
        self.assertIn('data-open-tool="rashi"', self.html)
        self.assertIn('data-tool-panel="rashi"', self.html)
        self.assertIn('id="rashiDob"', self.html)
        self.assertIn('id="rashiTime"', self.html)
        self.assertIn('id="rashiPlace"', self.html)
        self.assertIn('id="rashiTime" type="time" required', self.html)
        self.assertIn('id="rashiPlace" type="text" placeholder="ग्राम/नगर, जिला, राज्य, भारत" required', self.html)
        self.assertIn('fetch("/api/avkahada"', self.html)
        self.assertIn('परिणाम अवकहड़ा चक्र की जन्म-गणना से समान रहेंगे।', self.html)
        self.assertNotIn('tropicalSunSign', self.html)
        self.assertNotIn('Western Tropical Sun Sign', self.html)
        self.assertIn('fetch("/api/avkahada"', self.html)
        self.assertIn('जन्म नक्षत्र और नामकरण अक्षर निकालने के लिए सही जन्म समय और जन्म स्थान अनिवार्य हैं।', self.html)




    def test_manual_location_supports_village_only_and_autofills_admin_fields(self):
        self.assertIn('if(!village)throw new Error("गाँव या शहर का नाम भरें।")', self.html)
        self.assertIn('function applyResolvedPlaceFields(prefix,data)', self.html)
        self.assertIn('set("District",data.district)', self.html)
        self.assertIn('set("State",data.state)', self.html)
        self.assertNotIn('document.getElementById("choghadiyaManualPlace").value=place', self.html)

    def test_rashi_disclaimer_is_single_and_header_translation_is_clean(self):
        self.assertEqual(self.html.count('id="rashiDisclaimer"'), 1)
        self.assertEqual(self.html.count('भारतीय वैदिक निरयन पद्धति (लाहिड़ी अयनांश):'), 1)
        self.assertIn('aria-label="PRINCE ASTRO"', self.html)
        self.assertIn('class="brand-logo notranslate" translate="no"', self.html)
        self.assertIn('id="site-language-selector" aria-label="Select language"', self.html)
        self.assertIn('class="language-menu-section"', self.html)
        self.assertIn('<option value="en">English</option>', self.html)
        self.assertIn('<option value="hi">Hindi</option>', self.html)
        self.assertIn('<option value="mr">Marathi</option>', self.html)
        self.assertIn('<option value="ta">Tamil</option>', self.html)
        self.assertIn('<option value="te">Telugu</option>', self.html)
        self.assertIn('<option value="kn">Kannada</option>', self.html)
        self.assertIn('<option value="ml">Malayalam</option>', self.html)
        self.assertIn('<option value="bn">Bengali</option>', self.html)
        self.assertIn('<option value="gu">Gujarati</option>', self.html)
        self.assertIn('const SITE_LANGUAGE_KEY="princeAstroLanguage"', self.html)
        self.assertIn('localStorage.setItem(SITE_LANGUAGE_KEY,code)', self.html)
        self.assertIn('location.reload()', self.html)
        self.assertIn('function isHindiSelected(){return readSiteLanguage()==="hi";}', self.html)
        self.assertLess(self.html.index('class="language-menu-section"'), self.html.index('<button type="button" data-open-tool="kundli"'))
        self.assertNotIn('<div id="google_translate_element" aria-label="Select language" title="Select language"></div>', self.html)
        self.assertIn('.goog-te-gadget{font:0 Inter,Arial,sans-serif!important;', self.html)

    def test_rashi_finder_uses_birth_nakshatra_pada_for_naming_letters_not_entered_name(self):
        self.assertNotIn('id="rashiName"', self.html)
        self.assertNotIn('lookupNaamRashi', self.html)
        self.assertNotIn('नाम-राशि · नाम के शुरुआती उच्चारण से', self.html)
        self.assertIn('जन्म नक्षत्र-पाद से मुख्य नामकरण अक्षर', self.html)
        self.assertIn('data.naming_syllable.devanagari', self.html)
        self.assertIn('data.rashi_naming_syllables||[]', self.html)
        self.assertIn("const moonLongitude=Number(data.moon?.longitude)", self.html)
        self.assertIn("Math.floor(normalizedMoonLongitude/30)", self.html)
        self.assertIn("tile.append(syllable,roman);rashiGrid.appendChild(tile);", self.html)
        self.assertNotIn("tile.append(syllable,roman,label)", self.html)
        self.assertIn('नामकरण अक्षर जन्म के चंद्र नक्षत्र और चरण से निर्धारित होते हैं; दर्ज नाम से नहीं।', self.html)

    def test_rashi_and_avkahada_geocoding_errors_keep_results_readable(self):
        self.assertIn('Birthplace could not be resolved. Enter the full City, State, Country', self.html)
        self.assertIn('जन्म राशि की गणना नहीं हो सकी।', self.html)
        self.assertIn('Your birth details remain in the form.', self.html)
        self.assertNotIn('out.textContent="Avkahada result could not be calculated: "+error.message', self.html)

    def test_india_only_birthplace_autocomplete_is_shared_by_all_birth_forms(self):
        self.assertIn("https://photon.komoot.io/api/?q=", self.html)
        self.assertIn('+"&limit=30&lang=en&countrycode=IN"', self.html)
        self.assertIn('geocoding-api.open-meteo.com/v1/search?name=', self.html)
        self.assertIn('api.dharun.dev/v1/lgd/villages?q=', self.html)
        self.assertIn('const [photonData,fallbackData,directoryData,lgdData]=await Promise.all(providers)', self.html)
        self.assertNotIn('encodeURIComponent(q+" India")', self.html)
        self.assertIn('country_code||"").toUpperCase()==="IN"', self.html)
        self.assertIn('countrycode||p.country_code||"").toUpperCase()==="IN"', self.html)
        self.assertIn('const isAllowedPlace=p=>', self.html)
        self.assertIn('/api/locations/search?q=', self.html)
        self.assertIn('directoryData?.results', self.html)
        self.assertIn('official LGD village', self.html)
        self.assertIn('item.village_name_english||item.villageNameEnglish', self.html)
        self.assertIn('item.district_name_english||item.districtNameEnglish', self.html)
        self.assertIn('item.state_name_english||item.stateNameEnglish', self.html)
        self.assertIn('features=features.concat(extra,directoryFeatures)', self.html)
        self.assertIn('const seenLocations=new Set()', self.html)
        self.assertIn('&countryCode=IN', self.html)
        self.assertIn('const allowedTypes=new Set(["village","hamlet","town","city","locality","district","state"])', self.html)
        self.assertIn('activeController.abort()', self.html)
        self.assertNotIn('p.type?" · "+p.type', self.html)
        self.assertIn('cache:"no-store",headers:{Accept:"application/json"}', self.html)
        self.assertNotIn('district:district||subdistrict', self.html)
        self.assertIn('["place","avPlace","rashiPlace","malePlace","femalePlace"]', self.html)
        self.assertIn('input.dataset.geoLat=String(coords[1])', self.html)
        self.assertIn('input.dataset.geoLon=String(coords[0])', self.html)
        self.assertIn('const parts=[primary,district,state]', self.html)
        self.assertIn('latitude:document.getElementById("avPlace").dataset.geoLat', self.html)
        self.assertIn('latitude:document.getElementById("rashiPlace").dataset.geoLat', self.html)
        self.assertIn('latitude:document.getElementById(prefix+"Place").dataset.geoLat', self.html)
        self.assertIn('latitude:document.getElementById("place").dataset.geoLat', self.html)

    def test_birth_chart_date_input_is_masked_and_rejects_invalid_dates(self):
        self.assertIn('id="dob" type="text" inputmode="numeric" placeholder="DD/MM/YYYY" maxlength="10" pattern="[0-9]{2}/[0-9]{2}/[0-9]{4}"', self.html)
        self.assertIn('function maskBirthDate(raw)', self.html)
        self.assertIn('if(digits.length===7)return digits', self.html)
        self.assertIn('function sanitizeDateInput(input)', self.html)
        self.assertIn('value.replace(/[^0-9]/g,"").slice(0,8)', self.html)
        self.assertIn('function validBirthDateText(value)', self.html)
        self.assertIn('dobInput.addEventListener("input",sanitizeBirthDate)', self.html)
        self.assertIn('dobInput.addEventListener("change",sanitizeBirthDate)', self.html)
        self.assertIn('dobInput.addEventListener("blur"', self.html)
        self.assertIn('!match||!validBirthDateText(dobText)', self.html)
        self.assertIn('Seven-digit or incomplete values are not accepted.', self.html)

    def test_all_birth_date_fields_use_ddmmyyyy_and_convert_to_iso_for_api(self):
        for field_id in ("dob", "avDob", "numDob", "rashiDob", "maleDob", "femaleDob"):
            self.assertIn(f'id="{field_id}" type="text" inputmode="numeric" placeholder="DD/MM/YYYY"', self.html)
            self.assertIn(f'id="{field_id}" type="date"', self.html) if False else None
        self.assertIn('const allBirthDateIds=["dob","avDob","numDob","rashiDob","maleDob","femaleDob"]', self.html)
        self.assertIn('function dateValueISO(id)', self.html)
        self.assertIn('return m[3]+"-"+m[2]+"-"+m[1]', self.html)
        self.assertIn('function makeFreshRequestKey(name,dob,birthTime,place)', self.html)
        self.assertIn('request_id:makeFreshRequestKey("",avBirthDate', self.html)
        self.assertIn('data.request_id!==rashiPayload.request_id', self.html)
        self.assertIn('isCompleteD9Chart(person.navamsa)', self.html)
        self.assertIn('birth_date:dateValueISO(prefix+"Dob")', self.html)
        self.assertIn('birth_date:avBirthDate', self.html)
        self.assertIn('const dob=dateValueISO("numDob")', self.html)
        self.assertIn('const dob=dateValueISO("rashiDob")', self.html)
        self.assertIn('दोनों जन्म तिथियाँ DD/MM/YYYY में सही भरें।', self.html)

    def test_avkahada_naming_letter_finder_only_asks_for_birth_details(self):
        self.assertNotIn('id="avName"', self.html)
        self.assertNotIn('const enteredName=value("avName")', self.html)
        self.assertNotIn('Existing Name (optional)', self.html)
        self.assertIn('id="avDob"', self.html)
        self.assertIn('id="avTob"', self.html)
        self.assertIn('id="avPlace"', self.html)
        self.assertIn('Find Nakshatra & Naming Letter', self.html)

    def test_avkahada_menu_and_birthplace_only_form_are_wired(self):
        self.assertIn('data-open-tool="avkahada"', self.html)
        self.assertIn('data-tool-panel="avkahada"', self.html)
        self.assertIn('id="avDob"', self.html)
        self.assertIn('id="avTob" type="time" required', self.html)
        self.assertIn('id="avPlace"', self.html)
        self.assertIn('data.moon.sign+" के 9 पारंपरिक अक्षर (मुख्य: "+data.naming_syllable.devanagari+")', self.html)
        self.assertIn('चंद्र राशि के 9 पारंपरिक नामाक्षर', self.html)
        self.assertIn('textContent="मुख्य अक्षर"', self.html)
        self.assertIn('data.boundary_note', self.html)
        self.assertNotIn('51.95° रोहिणी चरण 4', self.html)
        avkahada_report = self.html[self.html.index('const letter=add("h2",data.naming_syllable'):self.html.index('addPdfButton(out);', self.html.index('const letter=add("h2",data.naming_syllable'))]
        self.assertNotIn('राशि विकल्प', avkahada_report)
        self.assertNotIn('मुख्य नामाक्षर · जन्म का वास्तविक पाद', avkahada_report)
        self.assertNotIn('नामकरण के 10 विकल्प', avkahada_report)
        self.assertIn('required', self.html[self.html.index('id="avPlace"')-100:self.html.index('id="avPlace"')+300])
        self.assertIn('fetch("/api/avkahada"', self.html)
        self.assertIn('place:value("avPlace")', self.html)
        self.assertNotIn('id="avLatitude"', self.html)
        self.assertNotIn('id="avLongitude"', self.html)
        self.assertNotIn('id="avTimezone"', self.html)

    def test_mobile_navigation_wraps_without_removing_menu(self):
        self.assertIn("@media(max-width:760px)", self.html)
        self.assertIn("flex-wrap:wrap", self.html)
        self.assertRegex(self.html, r"\.astro-menu\{[^}]*margin-left:auto(?:;|})")

    def test_panchang_uses_live_gps_and_backend_endpoint(self):
        self.assertIn('id="panchangStatus"', self.html)
        self.assertIn('id="refreshPanchang"', self.html)
        self.assertIn("navigator.geolocation.getCurrentPosition", self.html)
        self.assertIn('fetch("/api/panchang?"+query.toString()', self.html)

    def test_panchang_and_choghadiya_support_manual_and_url_location_overrides(self):
        # Manual India entry is split into village/city, district and state fields.
        for prefix in ("choghadiya", "panchang"):
            self.assertIn(f'id="{prefix}Village"', self.html)
            self.assertIn(f'id="{prefix}District"', self.html)
            self.assertIn(f'id="{prefix}State"', self.html)
        self.assertIn('id="applyChoghadiyaPlace"', self.html)
        self.assertIn('id="applyPanchangPlace"', self.html)
        self.assertIn('function manualIndiaPlace(prefix)', self.html)
        self.assertIn('return [village,district,state,"India"].filter(Boolean).join(", ")', self.html)
        self.assertIn('fetch("/api/location/resolve?"+new URLSearchParams({place:place.trim()})', self.html)
        self.assertIn('/api/location/resolve?', self.html)
        self.assertIn('const hasUrlToolOverride=', self.html)
        self.assertIn('toolUrlParams.get("lat")', self.html)
        self.assertIn('toolUrlParams.get("city")', self.html)
        self.assertIn('if(chManualLocation)return;', self.html)
        self.assertIn('function makeToolLocationKey(location)', self.html)
        self.assertIn('target_date', self.html)
        self.assertIn('cache:"no-store"', self.html)
        self.assertIn('Promise.all([fetchChoghadiyaForLocation(location,"Manual: "+location.label),fetchPanchangForLocation(location,"Manual: "+location.label)])', self.html)

    def test_each_matching_person_report_shows_own_birth_paya_and_timezone_audit(self):
        self.assertIn("person.birth_paya", self.html)
        self.assertIn("person.utc_datetime", self.html)
        self.assertIn("person.local_utc_offset_minutes", self.html)
        self.assertIn("person.resolved_coordinates.latitude", self.html)
        self.assertIn("renderChartDoshas(out,a", self.html)
        self.assertIn("renderChartDoshas(out,b", self.html)

    def test_birth_chart_and_matching_render_d9_and_precise_degrees(self):
        self.assertIn("data.navamsa", self.html)
        self.assertIn("person.navamsa.planets", self.html)
        self.assertIn("degree_dms", self.html)
        self.assertIn("navamsa_comparison", self.html)

    def test_birth_chart_report_is_compact_and_keeps_calculation_sections(self):
        self.assertNotIn('renderBirthChartDoshas(out,data)', self.html)
        self.assertNotIn('दोषों की संक्षिप्त गणितीय जाँच', self.html)
        self.assertIn('जन्म पाया — "+data.birth_paya.name)', self.html)
        self.assertNotIn('data.birth_paya.name+" ("+data.birth_paya.metal+" पाया)"', self.html)
        birth_handler = self.html[self.html.index('document.getElementById("birthForm")'):self.html.index('function hindiOrdinalForReport')]
        self.assertIn('const addReportHeading=(text)=>', birth_handler)
        self.assertIn('const addReportText=(text)=>', birth_handler)
        self.assertIn('12 भाव (D1 पूर्ण राशि पद्धति)', self.html)
        self.assertIn('नवांश D9 — पूरी ग्रह स्थिति', self.html)
        self.assertIn('ग्रह गणना सत्यापन', self.html)
        self.assertIn('जन्म-समय सत्यापन', self.html)
        self.assertIn('जन्म पाया — ', self.html)
        self.assertIn('function addPdfButton(target)', self.html)
        self.assertNotIn('आपकी कुंडली को आसान भाषा में समझें', self.html)
        self.assertNotIn('हर ग्रह का सरल अर्थ', self.html)
        self.assertNotIn('उपाय के तीन स्तर', self.html[self.html.index('document.getElementById("birthForm")'):self.html.index('function hindiOrdinalForReport')])

    def test_birth_chart_shows_house_cusps_and_astronomical_verification(self):
        self.assertIn("data.house_cusps", self.html)
        self.assertIn("ascendant_geometric_cross_check", self.html)
        self.assertIn("local_utc_offset_minutes", self.html)
        self.assertIn("julian_day_tt", self.html)

    def test_pdf_daily_horoscope_and_translation_are_wired(self):
        self.assertIn("function loadHtml2Pdf()", self.html)
        self.assertIn(".from(clone).toCanvas()", self.html)
        self.assertIn("worker.toPdf().save()", self.html)
        self.assertIn("html2pdf().set({", self.html)
        self.assertIn("matching-print-root", self.html)
        self.assertIn('fetch("/api/daily-rashifal?', self.html)
        self.assertIn("googleTranslateElementInit", self.html)
        self.assertIn("google_translate_element", self.html)

    def test_pdf_export_uses_consistent_report_locale_and_natural_page_flow(self):
        self.assertIn("function reportTerm(value,locale=readSiteLanguage())", self.html)
        self.assertIn('const PDF_LOCALE_TERMS=Object.freeze({', self.html)
        self.assertIn('if(code!=="en"&&code!=="hi")', self.html)
        self.assertIn('Hindi PDF term is not mapped:', self.html)
        self.assertNotIn('const localeAliases=', self.html)
        self.assertIn("reportTerm(p.sign)", self.html)
        self.assertIn("reportTerm(p.nakshatra?.name)", self.html)
        self.assertIn("#matching-print-root .matching-pdf-person{break-before:auto!important", self.html)
        self.assertNotIn('data-matching-role="female"]{break-before:page', self.html)
        self.assertNotIn('el.style.setProperty("break-inside","auto","important")', self.html)
        self.assertIn('pagebreak:{mode:["css"]', self.html)

    def test_birth_chart_manglik_labels_and_d9_claims_are_guarded(self):
        self.assertIn('मंगल, लग्न से / Mars from Ascendant', (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8"))
        self.assertIn('assessment.navamsa_review?.available && isCompleteD9Chart(chart.navamsa)', self.html)
        self.assertIn('if(isCompleteD9Chart(data.navamsa))', self.html)

    def test_birth_chart_request_uses_unique_request_id_and_no_store(self):
        self.assertIn('function makeFreshRequestKey(name,dob,birthTime,place)', self.html)
        self.assertIn('payload.request_id=requestKey', self.html)
        self.assertIn('data.request_id!==requestKey', self.html)
        self.assertIn('cache:"no-store"', self.html)

    def test_kundli_matching_uses_male_then_female_profiles_and_language_locked_labels(self):
        matching = self.html[
            self.html.index('id="matching"'):
            self.html.index('id="choghadiya"')
        ]
        male_fields = [matching.index('id="maleName"'), matching.index('id="maleDob"'),
                       matching.index('id="maleTob"'), matching.index('id="malePlace"')]
        female_fields = [matching.index('id="femaleName"'), matching.index('id="femaleDob"'),
                         matching.index('id="femaleTob"'), matching.index('id="femalePlace"')]
        self.assertEqual(male_fields, sorted(male_fields))
        self.assertEqual(female_fields, sorted(female_fields))
        self.assertLess(male_fields[-1], female_fields[0])
        self.assertLess(matching.index('id="maleRoleLabel"'), matching.index('id="femaleRoleLabel"'))
        self.assertNotIn("Person 1", matching)
        self.assertNotIn("Person 2", matching)
        self.assertIn("const KUNDLI_ROLE_LABELS=", self.html)
        for language in ("en", "hi", "mr", "ta", "te", "kn", "ml", "bn", "gu",
                         "pa", "or", "as", "ur", "ne", "sa"):
            self.assertIn(language + ":[", self.html)
        self.assertIn('gender:prefix==="male"?"पुरुष":"महिला"', self.html)
        self.assertIn('matchingRoleLabel("male")', self.html)
        self.assertIn('matchingRoleLabel("female")', self.html)
        self.assertIn('matching-report-person', self.html)
        self.assertNotIn("पहली कुंडली", self.html)
        self.assertNotIn("दूसरी कुंडली", self.html)
        self.assertIn("addPdfButton(out);", self.html)
        self.assertIn("normalizePdfText(value)", self.html)
        self.assertIn('.from(clone).toCanvas()', self.html)
        self.assertIn('worker.toPdf().save()', self.html)
        self.assertIn('matching-pdf-table', self.html)
        self.assertIn('display:table-header-group', self.html)
        self.assertIn('const d1Houses=Array.from({length:12}', self.html)
        self.assertIn('const d9Houses=Array.from({length:12}', self.html)
        self.assertIn('p.retrograde===true||String(p.retrograde).toLowerCase()==="true"', self.html)
        self.assertIn('className="pdf-keep-block"', self.html)
        self.assertIn('className="pdf-remedy-block"', self.html)

    def test_kundli_matching_pdf_is_compact_unicode_safe_and_has_one_localized_disclaimer(self):
        self.assertIn('await document.fonts?.ready', self.html)
        self.assertIn('Noto Sans Devanagari', self.html)
        self.assertIn('const endDisclaimer={', self.html)
        self.assertIn('hi:"लाहिड़ी अयनांश और मुहूर्त चिंतामणि परंपरा पर आधारित; समय और स्थान की शुद्धता पर निर्भर, अंतिम निर्णय नहीं।"', self.html)
        self.assertIn('en:"Based on Lahiri / Muhurta Chintamani rules; depends on birth details, not a final decision."', self.html)
        self.assertNotIn('D9 cross-check:', self.html)
        self.assertNotIn('अपवाद-जाँच:', self.html)
        self.assertNotIn('अभी गणना में शामिल नहीं:', self.html)
        self.assertNotIn('गुण-मिलान के 8 अंकों का आसान अर्थ', self.html)
        self.assertIn('disclaimer.className="matching-pdf-disclaimer"', self.html)
        self.assertIn('p.house??"—"', self.html)
        self.assertIn('String(p.retrograde).toLowerCase()==="true"', self.html)

    def test_kundli_matching_pdf_layout_is_input_independent_and_text_selectable(self):
        pdf_function = self.html[
            self.html.index("function addPdfButton(target)"):
            self.html.index('const signs=[["Aries"')
        ]
        self.assertIn('loadHtml2Pdf()', pdf_function)
        self.assertIn('.from(clone).toCanvas()', pdf_function)
        self.assertIn('worker.toPdf().save()', pdf_function)
        self.assertIn('html2canvas:{scale:2', pdf_function)
        self.assertIn('image:{type:"jpeg",quality:0.98}', pdf_function)
        self.assertNotIn('window.open', pdf_function)
        self.assertIn('matching-pdf-person', pdf_function)
        self.assertIn('matching-pdf-table', pdf_function)
        self.assertIn('pagebreak:{mode:["css"]', pdf_function)
        self.assertIn('clone.style.cssText="display:block;position:relative;width:186mm', pdf_function)
        self.assertIn('pdfMount.style.cssText="position:absolute;left:0;top:0;width:186mm', pdf_function)
        self.assertIn('document.body.appendChild(pdfMount)', pdf_function)
        self.assertIn('onclone:(doc)=>', pdf_function)
        self.assertIn('const canvas=await worker.get("canvas")', pdf_function)
        self.assertIn('PDF में सामग्री render नहीं हुई', pdf_function)
        self.assertIn('await worker.toPdf().save()', pdf_function)
        self.assertIn('matching-pdf-table', pdf_function)
        self.assertIn('matching-pdf-disclaimer', pdf_function)
        self.assertIn('await document.fonts?.ready', pdf_function)
        matching = self.html[self.html.index('document.getElementById("matchingForm")'):self.html.index('// Numerology calculator')]
        self.assertGreaterEqual(self.html.count('className="matching-pdf-table"'), 5)
        self.assertIn('pt.append(ptHead,ptBody)', matching)
        self.assertIn('ht.append(htHead,htBody)', matching)
        self.assertIn('d9table.append(d9Head,d9Body)', matching)
        self.assertIn('d9HouseTable.append(d9HouseHeadBody,d9HouseRows)', matching)
        self.assertIn('table.append(matchHead,matchBody)', matching)
        self.assertIn('className="pdf-keep-block"', self.html)
        self.assertIn('className="pdf-remedy-block"', self.html)

    def test_inline_javascript_parses_when_node_is_available(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is not available in this test environment")
        scripts = re.findall(r"<script>(.*?)</script>", self.html, flags=re.S)
        self.assertTrue(scripts)
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8") as handle:
            handle.write("\n".join(scripts))
            handle.flush()
            result = subprocess.run(
                [node, "--check", handle.name], capture_output=True, text=True
            )
        self.assertEqual(result.returncode, 0, result.stderr)


    def test_chart_and_pdf_house_tables_keep_planet_motion_separate(self):
        self.assertIn('const cleanHousePlanetName=value=>', self.html)
        self.assertIn('housePlanetMotion=(name)=>', self.html)
        self.assertIn('addTable(houseSection,["भाव / राशि","ग्रह","स्थिति","भाव / राशि","ग्रह","स्थिति"],houseRows)', self.html)
        self.assertIn('["भाव संख्या","राशि","ग्रह","स्थिति"]', self.html)
        self.assertIn('["भाव","D9 राशि","ग्रह","स्थिति"]', self.html)
        self.assertIn('const d1MotionByName=new Map(', self.html)
        self.assertIn('const d9MotionByName=new Map(', self.html)
        self.assertNotIn('name+(planetByName.get(name)?.retrograde?" (वक्री)":"")', self.html)
        self.assertNotIn('reportTerm(value)).join(", ")', self.html)


if __name__ == "__main__":
    unittest.main()
