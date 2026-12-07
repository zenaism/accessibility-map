"""The reports dashboard: street and place reports become an Excel file and a safe local page."""

from openpyxl import load_workbook

from atlas import reports_dashboard as rd

JPEG = b"\xff\xd8\xff\xe0" + b"x" * 20
STREET = [
    {
        "id": "abcdef12-0000-4000-8000-000000000000",
        "created_at": "2026-11-30T10:00:00+00:00",
        "observed_at": None,
        "status": "new",
        "category": "curb_ramps",
        "severity": "blocked",
        "street_label": "6th St at Vine St <b>",
        "lat": 39.1,
        "lon": -84.5,
        "note": "</script><script>alert(1)</script>",
        "photo_count": 1,
        "region": "cincinnati",
    }
]
PLACE = [
    {
        "id": "12345678-0000-4000-8000-000000000000",
        "created_at": "2026-11-16T10:00:00+00:00",
        "status": "fixed",
        "category": "wrong_info",
        "place_name": "Cafe",
        "description": "Wrong hours",
        "photo": None,
    }
]


def test_xlsx_has_a_sheet_per_kind_and_a_summary(tmp_path):
    photos = [{"report_id": STREET[0]["id"], "position": 1, "photo": "\\x" + JPEG.hex()}]
    street = rd.street_rows(STREET, photos, tmp_path)
    place = rd.place_rows(PLACE)
    wb = load_workbook(rd.write_xlsx(street, place, tmp_path / "r.xlsx"))
    assert wb.sheetnames == ["Summary", "Street reports", "Place reports"]
    s = wb["Street reports"]
    assert s["A2"].value == "ABCDEF12" and s["E2"].value == "Curb ramps, new/repair"
    assert (tmp_path / "street_photos" / "ABCDEF12_1.jpg").read_bytes() == JPEG
    assert wb["Place reports"]["D2"].value == "Information is wrong"
    # severity reads as the form's words in both sheets; a place report from before the question has none
    assert s["F1"].value == "severity" and s["F2"].value == "High"
    assert wb["Place reports"]["E1"].value == "severity" and wb["Place reports"]["E2"].value is None
    assert rd.place_rows([{**PLACE[0], "severity": "moderate"}])[0]["severity"] == "Moderate"


def test_dashboard_data_cannot_close_the_script_tag(tmp_path):
    page = rd.write_dashboard(rd.street_rows(STREET, [], tmp_path), rd.place_rows(PLACE), tmp_path / "d.html")
    text = page.read_text()
    assert "</script><script>alert(1)" not in text and "\\u003c/script>" in text
    assert "reports.xlsx" in text
