"""CDL reading tests. All card data is made up."""

import io
import math

import pytest
import zxingcpp
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app.cdl_scan import CdlReadError, parse_aamva, scan_cdl
from app.cdl_states import match_license_number

AAMVA = (
    "@\n\x1e\rANSI 636015090102DL00410279ZT03200007DLDAQT1234567\n"
    "DCAA\nDCBNONE\nDCDNONE\nDBA08152029\nDCSO'CONNOR-SMITH\nDACJOHN\nDADPAUL\n"
    "DBD08152024\nDBB01021985\nDAG123 MAIN ST\nDAIAUSTIN\nDAJTX\nDAK787010000  \nDCGUSA\nDDEN\r"
)


def _to_bytes(img: Image.Image, fmt: str, **kw) -> bytes:
    buf = io.BytesIO()
    img.save(buf, fmt, **kw)
    return buf.getvalue()


def _barcode_card() -> Image.Image:
    bc = zxingcpp.create_barcode(AAMVA, zxingcpp.BarcodeFormat.PDF417).to_image(scale=3)
    bc = (bc if isinstance(bc, Image.Image) else Image.fromarray(bc)).convert("RGB")
    card = Image.new("RGB", (bc.width + 200, bc.height + 300), "white")
    card.paste(bc, (100, 150))
    return card


# ---------- Back of the card (barcode) ----------

@pytest.mark.parametrize("fmt,mime", [("PNG", "image/png"), ("PDF", "application/pdf"), ("JPEG", "image/jpeg")])
def test_barcode_formats(fmt, mime):
    img = _barcode_card()
    if fmt == "JPEG":
        img = img.rotate(90, expand=True)  # phone held sideways
    r = scan_cdl(_to_bytes(img, fmt), mime)
    assert (r.source, r.first_name, r.last_name, r.cdl_number, r.cdl_state, str(r.cdl_expiry), r.license_class) == (
        "barcode", "John", "O'Connor-Smith", "T1234567", "TX", "2029-08-15", "A")


def test_barcode_state_mismatch_warns():
    r = scan_cdl(_to_bytes(_barcode_card(), "PNG"), "image/png", "CA")
    assert any("you chose CA" in w for w in r.warnings)


def test_canadian_dates_and_old_name_format():
    r = parse_aamva("@\n\x1e\rANSI 604428080002DL00410200DLDAQ123-456-789\nDAAMARTIN,ANNE,MARIE\nDBA20301231\nDCGCAN\nDAJON\nDCAD\n")
    assert (r.first_name, r.last_name, str(r.cdl_expiry)) == ("Anne", "Martin", "2030-12-31")
    assert r.warnings  # class D is not commercial


def test_unreadable_files():
    with pytest.raises(CdlReadError):
        scan_cdl(_to_bytes(Image.new("RGB", (600, 400), "white"), "PNG"), "image/png")
    with pytest.raises(CdlReadError):
        scan_cdl(b"not an image", "image/png")


# ---------- License number formats ----------

@pytest.mark.parametrize("raw,state,want", [
    ("12345678", "TX", "12345678"),
    ("I2345678", "TX", "12345678"),          # OCR read 1 as I
    ("A1234567", "CA", "A1234567"),
    ("41234567", "CA", "A1234567"),          # OCR read A as 4
    ("5123456789012", "FL", "S123456789012"),
    ("D12345678901", "IL", "D12345678901"),
    ("12ABC34567", "NH", "12ABC34567"),
    ("WDLABC12345D", "WA", "WDLABC12345D"),
    ("SMITH", "TX", None),
    ("DLN", "CA", None),
])
def test_license_number_formats(raw, state, want):
    got = match_license_number(raw, state)
    assert (got[0] if got else None) == want


# ---------- Front of the card (OCR) ----------

def _font(size, bold=True):
    try:
        return ImageFont.truetype("arialbd.ttf" if bold else "arial.ttf", size)
    except OSError:
        pytest.skip("Arial font not available")


def _front(title, fields):
    c = Image.new("RGB", (1012, 638), (226, 234, 244))
    d = ImageDraw.Draw(c)
    for k in range(0, 640, 9):  # security-pattern-like background
        d.line([(x, k + 14 * math.sin(x / 37 + k)) for x in range(0, 1012, 6)], fill=(205, 214, 230), width=1)
    d.rectangle((0, 0, 1012, 70), fill=(30, 60, 120))
    d.text((30, 14), title, font=_font(36), fill="white")
    d.rectangle((40, 110, 300, 440), fill=(150, 160, 175))  # photo
    for i, (label, value) in enumerate(fields):
        y = 100 + i * 52
        x = 330
        if label:
            d.text((x, y + 6), label, font=_font(20, False), fill=(170, 30, 30))
            x += 13 * len(label) + 10
        d.text((x, y), value, font=_font(30), fill="black")
    return c.filter(ImageFilter.GaussianBlur(0.7))


FRONTS = {
    "TX": ("TEXAS  DRIVER LICENSE  CDL",
           [("4d DLN", "12345678"), ("9 CLASS", "A"), ("1", "SAMPLE-DOE"), ("2", "JANE MARIE"),
            ("8", "123 MAIN ST, AUSTIN, TX 78701"), ("3 DOB", "01/02/1985"), ("4b EXP", "08/15/2029")],
           ("Jane", "Sample-Doe", "12345678", "2029-08-15")),
    "FL": ("FLORIDA  DRIVER LICENSE",
           [("4d DLN", "S530-421-79-123-0"), ("1", "TESTER"), ("2", "ALEX"), ("3 DOB", "05/12/1990"),
            ("4b EXP", "05/12/2031"), ("9 CLASS", "A")],
           ("Alex", "Tester", "S530421791230", "2031-05-12")),
    "NY": ("NEW YORK STATE",
           [("ID", "123 456 789"), ("", "EXAMPLE, CHRIS"), ("DOB", "11/30/1988"), ("EXPIRES", "11/30/2030"), ("CLASS", "A")],
           ("Chris", "Example", "123456789", "2030-11-30")),
}


@pytest.mark.parametrize("state", list(FRONTS))
def test_front_ocr(state):
    title, fields, want = FRONTS[state]
    r = scan_cdl(_to_bytes(_front(title, fields), "JPEG", quality=85), "image/jpeg", state)
    assert r.source == "ocr"
    assert (r.first_name, r.last_name, r.cdl_number, str(r.cdl_expiry)) == want
    assert r.cdl_state == state


def test_front_ocr_rotated_photo():
    title, fields, want = FRONTS["TX"]
    img = _front(title, fields).rotate(90, expand=True, fillcolor=(60, 50, 40))
    r = scan_cdl(_to_bytes(img, "JPEG", quality=85), "image/jpeg", "TX")
    assert (r.first_name, r.last_name, r.cdl_number, str(r.cdl_expiry)) == want


def test_scan_endpoint(client, auth):
    png = _to_bytes(_barcode_card(), "PNG")
    res = client.post("/api/drivers/scan-cdl", headers=auth, data={"state": "tx"}, files={"file": ("back.png", png, "image/png")})
    assert res.status_code == 200 and res.json()["cdl_number"] == "T1234567"
    bad = client.post("/api/drivers/scan-cdl", headers=auth, data={"state": "ZZ"}, files={"file": ("back.png", png, "image/png")})
    assert bad.status_code == 422
    states = client.get("/api/drivers/cdl-states", headers=auth).json()
    assert len(states) == 51 and {"code": "TX", "name": "Texas"} in states
    assert client.post("/api/drivers/scan-cdl", files={"file": ("back.png", png, "image/png")}).status_code == 401
