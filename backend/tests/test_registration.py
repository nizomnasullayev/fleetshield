"""Truck registration / cab card reading. All data is made up; no network calls."""

import io
from datetime import date

import pytest
import zxingcpp
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app import vehicle_scan
from app.vehicle_scan import (
    RegistrationReadError, _reg_dates, decode_vin, pick_vin, scan_registration, vin_valid,
)


def make_vin(first16: str) -> str:
    """Build a VIN with a correct check digit from 16 characters (position 9 left out)."""
    for check in "0123456789X":
        vin = first16[:8] + check + first16[8:]
        if vin_valid(vin):
            return vin
    raise AssertionError("no check digit fits")


VIN = make_vin("1FUJGLDRCLAB1234")  # fake Freightliner-style VIN


# ---------- VIN rules ----------

def test_vin_check_digit_and_repairs():
    assert vin_valid(VIN)
    assert not vin_valid(VIN[:16] + ("1" if VIN[16] != "1" else "2"))
    # I/O/Q never appear in a VIN: always read as 1/0/0
    assert pick_vin([VIN.replace("1", "I", 1)]) == (VIN, True)
    # printed with spaces and a label
    assert pick_vin([f"VIN: {VIN[:4]} {VIN[4:10]} {VIN[10:]}"]) == (VIN, True)
    # a lone misread digit is repaired when only one fix makes the check digit right
    assert VIN[14] == "2"
    misread = VIN[:14] + "Z" + VIN[15:]
    assert not vin_valid(misread)
    assert pick_vin([misread]) == (VIN, True)
    # no VIN at all
    assert pick_vin(["PLATE ABC1234", "EXPIRES 12/31/2026"]) == (None, False)


def test_registration_date_formats():
    assert date(2026, 12, 31) in _reg_dates("EXPIRES 12/31/2026")
    assert date(2026, 12, 31) in _reg_dates("VALID THRU 2026-12-31")
    assert date(2026, 12, 31) in _reg_dates("EXP DEC 31, 2026")
    assert date(2026, 12, 31) in _reg_dates("EXP 31-DEC-2026")
    assert _reg_dates("EXP 12/2026") == [date(2026, 12, 31)]   # month only = last day
    assert _reg_dates("EXPIRES FEB 2028") == [date(2028, 2, 29)]
    assert _reg_dates("13/45/2026") == []


# ---------- Whole documents ----------

def _font(size, bold=False):
    try:
        return ImageFont.truetype("arialbd.ttf" if bold else "arial.ttf", size)
    except OSError:
        pytest.skip("Arial font not available")


def _cab_card() -> Image.Image:
    """IRP cab card style: label then value on each row."""
    img = Image.new("RGB", (1400, 820), (250, 250, 244))
    d = ImageDraw.Draw(img)
    d.text((40, 30), "STATE OF TEXAS  APPORTIONED CAB CARD", font=_font(40, True), fill=(20, 40, 90))
    rows = [
        ("UNIT NO.", "101"), ("PLATE NO.", "R123456"), ("VIN", VIN), ("YEAR", "2021"),
        ("MAKE", "FRHT"), ("EXPIRATION DATE", "12/31/2026"), ("ISSUED", "01/02/2026"),
    ]
    for i, (label, value) in enumerate(rows):
        y = 120 + i * 92
        d.text((40, y + 6), label, font=_font(30), fill=(90, 90, 90))
        d.text((460, y), value, font=_font(40, True), fill="black")
    return img.filter(ImageFilter.GaussianBlur(0.6))


def _table_registration() -> Image.Image:
    """State registration style: a header row with values printed underneath."""
    img = Image.new("RGB", (1700, 900), "white")
    d = ImageDraw.Draw(img)
    d.text((40, 30), "ILLINOIS VEHICLE REGISTRATION CARD", font=_font(44, True), fill="black")
    headers = [("PLATE", 40, "P1316184"), ("YEAR", 380, "2023"), ("MAKE", 600, "VOLV"), ("VIN", 900, VIN)]
    for label, x, value in headers:
        d.text((x, 180), label, font=_font(30), fill=(80, 80, 80))
        d.text((x, 240), value, font=_font(38, True), fill="black")
    d.text((40, 400), "EXPIRES", font=_font(30), fill=(80, 80, 80))
    d.text((40, 460), "03/31/2027", font=_font(38, True), fill="black")
    return img


def _jpeg(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def test_cab_card_photo():
    r = scan_registration(_jpeg(_cab_card()), "image/jpeg")
    assert r.source == "ocr"
    assert (r.vin, r.vin_valid, r.unit_number, r.plate_number) == (VIN, True, "101", "R123456")
    assert (r.year, r.make, r.plate_state, r.registration_expiry) == (2021, "Freightliner", "TX", date(2026, 12, 31))


def test_table_style_registration():
    r = scan_registration(_jpeg(_table_registration()), "image/jpeg")
    assert (r.vin, r.plate_number, r.year, r.make, r.plate_state) == (VIN, "P1316184", 2023, "Volvo", "IL")
    assert r.registration_expiry == date(2027, 3, 31)


def _text_pdf(lines: list[tuple[int, int, str]]) -> bytes:
    """A minimal digital PDF with real text (like a registration printed from a state website)."""
    stream = "BT /F1 12 Tf " + " ".join(f"1 0 0 1 {x} {y} Tm ({t}) Tj" for x, y, t in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = "%PDF-1.4\n", []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{obj}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n" + "".join(f"{o:010d} 00000 n \n" for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return out.encode("latin-1")


def test_digital_pdf_is_read_without_ocr(monkeypatch):
    monkeypatch.setattr(vehicle_scan, "ocr_until", lambda *a, **k: pytest.fail("OCR should not run"))
    pdf = _text_pdf([
        (50, 740, "STATE OF OHIO  BUREAU OF MOTOR VEHICLES"),
        (50, 700, "REGISTRATION"), (50, 660, "PLATE NUMBER: PKT4821"), (50, 640, f"VIN: {VIN}"),
        (50, 620, "YEAR: 2019   MAKE: KW"), (50, 600, "VALID THROUGH: 2026-09-30"),
    ])
    r = scan_registration(pdf, "application/pdf")
    assert (r.vin, r.plate_number, r.year, r.make, r.plate_state) == (VIN, "PKT4821", 2019, "Kenworth", "OH")
    assert r.registration_expiry == date(2026, 9, 30)
    assert "text in the PDF" in r.warnings[0]


def test_vin_barcode_wins(monkeypatch):
    bc = zxingcpp.create_barcode(VIN, zxingcpp.BarcodeFormat.Code39).to_image(scale=3)
    bc = (bc if isinstance(bc, Image.Image) else Image.fromarray(bc)).convert("RGB")
    page = Image.new("RGB", (bc.width + 200, bc.height + 300), "white")
    page.paste(bc, (100, 150))
    monkeypatch.setattr(vehicle_scan, "ocr_until", lambda *a, **k: [])
    r = scan_registration(_jpeg(page), "image/jpeg")
    assert (r.source, r.vin, r.vin_valid) == ("barcode", VIN, True)
    assert any("Couldn't find: plate number, expiry date" in w for w in r.warnings)


def test_vin_decoder_fills_make_model_year(monkeypatch):
    monkeypatch.setattr(vehicle_scan.settings, "vin_lookup", True)
    monkeypatch.setattr(vehicle_scan, "decode_vin", lambda vin: {"make": "Freightliner", "model": "Cascadia", "year": 2020})
    r = scan_registration(_jpeg(_cab_card()), "image/jpeg")
    assert (r.make, r.model, r.year) == ("Freightliner", "Cascadia", 2020)


def test_decode_vin_offline(monkeypatch):
    def boom(*a, **k):
        raise vehicle_scan.httpx.ConnectError("offline")
    monkeypatch.setattr(vehicle_scan.httpx, "get", boom)
    assert decode_vin(VIN) is None


def test_unreadable_registration():
    with pytest.raises(RegistrationReadError):
        scan_registration(_jpeg(Image.new("RGB", (800, 500), "white")), "image/jpeg")
    with pytest.raises(RegistrationReadError):
        scan_registration(b"nope", "application/pdf")


def test_scan_registration_endpoint(client, auth):
    res = client.post("/api/trucks/scan-registration", headers=auth,
                      files={"file": ("cab.jpg", _jpeg(_cab_card()), "image/jpeg")})
    assert res.status_code == 200, res.text
    assert res.json()["vin"] == VIN and res.json()["registration_expiry"] == "2026-12-31"
    res = client.post("/api/trucks/scan-registration", headers=auth,
                      files={"file": ("x.txt", b"hello", "text/plain")})
    assert res.status_code == 415


def test_texas_style_cab_card_headers():
    """Column headers side by side ("Unit Number" next to "Unladen Wgt") with values underneath."""
    img = Image.new("RGB", (1700, 700), "white")
    d = ImageDraw.Draw(img)
    d.text((300, 20), "TEXAS APPORTIONED REGISTRATION CAB CARD", font=_font(40, True), fill="black")
    d.text((600, 90), "Expires: February 28, 2027", font=_font(34, True), fill="black")
    cols = [("Plate", 40, "R864587"), ("Type", 260, "TT"), ("Unit Number", 420, "8464892"),
            ("Unladen Wgt", 700, "18100"), ("Gross Wgt", 980, "80000"), ("Axles", 1250, "3")]
    for label, x, value in cols:
        d.text((x, 220), label, font=_font(28), fill="black")
        d.text((x, 262), value, font=_font(32, True), fill="black")
    for label, x, value in [("Model Year", 40, "2023"), ("Make", 260, "PTRB"), ("Fuel", 420, "D"), ("VIN", 1100, VIN)]:
        d.text((x, 330), label, font=_font(28), fill="black")
        d.text((x, 372), value, font=_font(32, True), fill="black")
    r = scan_registration(_jpeg(img), "image/jpeg")
    assert (r.unit_number, r.plate_number, r.vin, r.year, r.make) == ("8464892", "R864587", VIN, 2023, "Peterbilt")
    assert (r.plate_state, r.registration_expiry) == ("TX", date(2027, 2, 28))


def test_missing_unit_and_plate_are_left_empty():
    """Some cab cards print no unit number or plate: those fields stay empty for the user to type."""
    img = Image.new("RGB", (1500, 500), "white")
    d = ImageDraw.Draw(img)
    d.text((40, 20), "TEXAS APPORTIONED REGISTRATION CAB CARD", font=_font(40, True), fill="black")
    d.text((40, 100), "Expires: February 28, 2027", font=_font(34, True), fill="black")
    for label, x, value in [("Type", 40, "TT"), ("Unladen Wgt", 260, "18100"), ("Gross Wgt", 560, "80000"),
                            ("VIN", 900, VIN)]:
        d.text((x, 220), label, font=_font(28), fill="black")
        d.text((x, 262), value, font=_font(32, True), fill="black")
    r = scan_registration(_jpeg(img), "image/jpeg")
    assert (r.unit_number, r.plate_number) == (None, None)
    assert r.vin == VIN and r.registration_expiry == date(2027, 2, 28)
    assert any("Couldn't find: plate number" in w for w in r.warnings)


def test_reg_year_is_not_the_model_year():
    from app.cdl_ocr import Line
    from app.vehicle_scan import _fields

    texts = ["REG YEAR: 2027", "PLATE", "MODEL YEAR", "R864587", "2023"]
    pos = [(0, 0), (0, 60), (300, 60), (0, 100), (300, 100)]
    lines = [Line(t, x, y, x + 200, y + 30) for t, (x, y) in zip(texts, pos)]
    assert _fields(lines)["year"] == 2023
