import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

import fitz
import pytesseract
from PIL import Image
from playwright.sync_api import sync_playwright


BASE = os.environ.get("PRINCE_ASTRO_URL", "http://127.0.0.1:8000")
BANNED = ("आपको", "एआरआईएस", "TAURUS", "लियो", "मछली", "जब तक", "फाउंडेशन")
ENGLISH_HEADERS = ("PLANET", "SIGN", "DEGREE", "HOUSE", "NAKSHATRA", "PADA")


def api(path, payload):
    request = urllib.request.Request(
        BASE + path, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.loads(response.read())


def audit_chart(chart):
    d9 = chart["navamsa"]
    assert d9["ascendant"]["sign"] in {
        "मेष", "वृषभ", "मिथुन", "कर्क", "सिंह", "कन्या",
        "तुला", "वृश्चिक", "धनु", "मकर", "कुंभ", "मीन"
    }
    assert isinstance(d9["ascendant"]["sign_index"], int)
    assert 0 <= d9["ascendant"]["sign_index"] < 12
    assert chart["manglik"]["traditional_indicator"] == any(
        chart["manglik"]["flags"].values()
    )
    d9_flag = chart["dosha_assessment"]["navamsa_review"]["manglik_indicator_in_d9"]
    assert d9_flag == any(
        chart["dosha_assessment"]["navamsa_review"]["manglik_flags_in_d9"].values()
    )


def export_report(page, form_id, fields, output, diagnostics_dir, browser_events):
    page.locator(form_id).scroll_into_view_if_needed()
    for selector, value in fields.items():
        if selector == "__coords__":
            continue
        page.locator(selector).fill(value)
    for selector, lat, lon in fields.get("__coords__", []):
        page.locator(selector).evaluate(
            "(el, p) => {el.dataset.geoLat=String(p[0]);el.dataset.geoLon=String(p[1]);}",
            [lat, lon]
        )
        coords = page.locator(selector).evaluate(
            "(el) => ({value:el.value, latitude:el.dataset.geoLat, longitude:el.dataset.geoLon})"
        )
        assert float(coords["latitude"]) == float(lat), f"{selector}: latitude not retained: {coords}"
        assert float(coords["longitude"]) == float(lon), f"{selector}: longitude not retained: {coords}"
        print(f"Verified browser coordinates for {selector}: {coords}", flush=True)

    result_id = "#result" if form_id == "#birthForm" else "#matchingResult"
    submit = page.locator(form_id + ' button[type="submit"]')
    assert submit.count() == 1, f"Submit selector mismatch: {form_id}"
    print(f"Submitting {form_id}; panel visible={page.locator(form_id).is_visible()}", flush=True)
    # Geocoder suggestion and Google Translate's hidden iframe can overlap the
    # submit button in headless Chromium. The test has already filled and
    # verified coordinates, so dispatch the real button click through overlays.
    submit.click(force=True)

    try:
        page.locator(result_id + " .pdf-report-btn").wait_for(state="attached", timeout=120000)
        page.locator(result_id + " .pdf-report-btn").wait_for(state="visible", timeout=15000)
    except Exception:
        diagnostics_dir.mkdir(parents=True, exist_ok=True)
        stem = output.stem
        screenshot = diagnostics_dir / f"{stem}-failure.png"
        dom_file = diagnostics_dir / f"{stem}-failure.html"
        page.screenshot(path=str(screenshot), full_page=True)
        dom_file.write_text(page.content(), encoding="utf-8")
        result = page.locator(result_id)
        print("PDF BUTTON FAILURE DIAGNOSTICS", flush=True)
        print("BROWSER ERRORS / FAILED RESPONSES:", *browser_events, sep="\\n", flush=True)
        print("URL:", page.url, flush=True)
        print("RESULT visible:", result.is_visible(), flush=True)
        print("RESULT text:", result.inner_text() if result.count() else "<missing>", flush=True)
        print("RESULT innerHTML:", result.inner_html() if result.count() else "<missing>", flush=True)
        print("FORM validity:", page.locator(form_id).evaluate("(f) => ({valid:f.checkValidity(), fields:[...f.elements].map(e=>({id:e.id,value:e.value,valid:e.checkValidity(),message:e.validationMessage}))})"), flush=True)
        print("Failure screenshot:", screenshot, "DOM:", dom_file, flush=True)
        raise

    with page.expect_download(timeout=120000) as download_info:
        page.locator(result_id + " .pdf-report-btn").click()
    download_info.value.save_as(str(output))
    assert output.exists() and output.stat().st_size > 8000


def pdf_text(path):
    doc = fitz.open(path)
    assert len(doc) >= 1
    chunks = []
    for page in doc:
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
        image_path = path.with_suffix(".png")
        pix.save(image_path)
        image = Image.open(image_path)
        chunks.append(pytesseract.image_to_string(image, lang="hin+eng", config="--psm 6"))
        image_path.unlink(missing_ok=True)
    return "\n".join(chunks)


def audit_pdf(path, case_name):
    text = pdf_text(path)
    upper = text.upper()
    for token in BANNED:
        # OCR can find a banned sign name inside an unrelated Hindi word
        # (for example, "लियो" inside "कुंडलियों"). Match complete tokens only.
        if re.search(r"[\\u0900-\\u097F]", token):
            pattern = rf"(?<![\\u0900-\\u097F]){re.escape(token)}(?![\\u0900-\\u097F])"
            assert not re.search(pattern, text), f"{case_name}: banned token {token!r}"
        else:
            assert token.upper() not in upper, f"{case_name}: banned token {token!r}"
    for line in text.splitlines():
        assert line.strip() != "।", f"{case_name}: stray danda-only line"
    for header in ENGLISH_HEADERS:
        # Exclude hyphenated compounds such as Whole-Sign while catching standalone labels.
        assert not re.search(rf"(?<![\\w-]){re.escape(header)}(?![\\w-])", upper), f"{case_name}: English header {header!r}"
    assert "नवांश" in text or "D9" in upper, f"{case_name}: D9 section missing"
    return text


def main():
    cases = [
        ("hyderabad-midnight", "1987-06-15", "00:05", "Hyderabad, Telangana, India", 17.3850, 78.4867),
        ("london-morning", "1991-03-22", "08:20", "London, England, UK", 51.5072, -0.1276),
        ("newyork-evening", "1984-11-09", "19:45", "New York, NY, USA", 40.7128, -74.0060),
    ]
    for name, dob, tob, place, lat, lon in cases:
        chart = api("/api/kundli", {
            "name": name, "birth_date": dob, "birth_time": tob, "place": place,
            "gender": "पुरुष", "latitude": lat, "longitude": lon,
        })
        audit_chart(chart)

    match_payload = {
        "male": {
            "name": "Sample Groom", "birth_date": "1987-06-15", "birth_time": "00:05",
            "place": "Hyderabad, Telangana, India", "gender": "पुरुष",
            "latitude": 17.3850, "longitude": 78.4867,
        },
        "female": {
            "name": "Sample Bride", "birth_date": "1991-03-22", "birth_time": "08:20",
            "place": "London, England, UK", "gender": "महिला",
            "latitude": 51.5072, "longitude": -0.1276,
        },
    }
    matching = api("/api/kundli-match", match_payload)
    audit_chart(matching["male"])
    audit_chart(matching["female"])
    for role in ("male", "female"):
        assert matching["manglik_comparison"][role]["traditional_indicator"] == matching[role]["manglik"]["traditional_indicator"]

    root = Path(os.environ.get('PDF_AUDIT_DIR', '/tmp/prince-astro-pdf-audit'))
    root.mkdir(parents=True, exist_ok=True)
    diagnostics_dir = root / 'diagnostics'
    diagnostics_dir.mkdir(parents=True, exist_ok=True)
    browser_events = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(accept_downloads=True)
        page.on("console", lambda message: browser_events.append(f"console[{message.type}]: {message.text}") if message.type == "error" else None)
        page.on("pageerror", lambda error: browser_events.append(f"pageerror: {error}"))
        page.on("requestfailed", lambda request: browser_events.append(f"requestfailed: {request.method} {request.url} :: {request.failure}"))
        page.on("response", lambda response: browser_events.append(f"bad-response: {response.status} {response.url}") if response.status >= 400 else None)
        page.on("request", lambda request: browser_events.append(f"API REQUEST {request.method} {request.url} body={request.post_data}") if "/api/" in request.url and request.method == "POST" else None)
        page.on("response", lambda response: browser_events.append(f"API RESPONSE {response.status} {response.url} body={response.text()[:2500]}") if "/api/" in response.url and response.request.method == "POST" else None)
        page.goto(BASE, wait_until="domcontentloaded", timeout=120000)
        page.evaluate("localStorage.setItem('princeAstroLanguage','hi')")
        page.reload(wait_until="domcontentloaded", timeout=120000)
        # Exercise the actual single-chart PDF button using the same three
        # distinct timezone/date/time inputs as the backend assertions.
        for name, dob, tob, place, lat, lon in cases:
            page.locator('[data-open-tool="kundli"]:visible').first.click()
            year, month, day = dob.split("-")
            fields = {
                "#fullname": name, "#dob": f"{day}/{month}/{year}",
                "#tob": tob, "#place": place,
                "__coords__": [("#place", lat, lon)],
            }
            pdf = root / f"{name}.pdf"
            export_report(page, "#birthForm", fields, pdf, diagnostics_dir, browser_events)
            audit_pdf(pdf, name)

        # The two-person matching path is also exercised through its real UI.
        page.locator('[data-open-tool="matching"]:visible').first.click()
        fields = {
            "#maleName": "Sample Groom", "#maleDob": "15/06/1987",
            "#maleTob": "00:05", "#malePlace": "Hyderabad, Telangana, India",
            "#femaleName": "Sample Bride", "#femaleDob": "22/03/1991",
            "#femaleTob": "08:20", "#femalePlace": "London, England, UK",
            "__coords__": [
                ("#malePlace", 17.3850, 78.4867),
                ("#femalePlace", 51.5072, -0.1276),
            ],
        }
        page.locator("#bothAdults").check()
        pdf = root / "matching.pdf"
        export_report(page, "#matchingForm", fields, pdf, diagnostics_dir, browser_events)
        audit_pdf(pdf, "matching")
        browser.close()
    if browser_events:
        print("BROWSER ERRORS / FAILED RESPONSES:", *browser_events, sep="\\n", flush=True)
    print("PDF_BROWSER_REGRESSION: 3 single-chart PDFs + 1 matching PDF audited; all assertions passed.")


if __name__ == "__main__":
    main()
