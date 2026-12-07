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


def _lines(*texts):
    from app.cdl_ocr import Line

    return [Line(t, 0, i * 40, 300, i * 40 + 30) for i, t in enumerate(texts)]


@pytest.mark.parametrize("texts,want", [
    (("1 DOE", "2 JANE ANN"), ("Jane", "Doe")),
    (("I DOE", "Z JANE ANN"), ("Jane", "Doe")),                  # tiny labels misread
    (("1", "DOE", "2", "JANE"), ("Jane", "Doe")),                # label above the value
    (("LN DOE", "FN JANE"), ("Jane", "Doe")),
    (("DOE, JANE A",), ("Jane", "Doe")),
    # only one label read; the other name is the neighboring line
    (("2 JANE ANN", "DOE", "JR", "8 100 MAIN ST"), ("Jane", "Doe")),     # Georgia order, "1" lost
    (("JANE ANN", "1 DOE", "JR", "8 100 MAIN ST"), ("Jane", "Doe")),     # Georgia order, "2" lost
    (("1 DOE", "JANE ANN", "8 100 MAIN ST"), ("Jane", "Doe")),           # usual order, "2" lost
    (("DOE", "2 JANE ANN", "8 100 MAIN ST"), ("Jane", "Doe")),           # usual order, "1" lost
    # no labels read: first two name lines after the license number
    (("NEW JERSEY", "DRIVER LICENSE", "DL J1234 56789 01234", "DOE", "JANE A", "SEX F", "EYES BRO"), ("Jane", "Doe")),
])
def test_name_rules(texts, want):
    from app.cdl_ocr import _pick_names

    first, last, _ = _pick_names(_lines(*texts), "J12345678901234")
    assert (first, last) == want


def test_signature_caption_beside_photo_is_not_a_name():
    """NJ-style layout: "Chief Administrator" sits left of the DL line, at the same height."""
    from app.cdl_ocr import Line, _pick_names

    lines = [
        Line("NEW JERSEY", 30, 10, 300, 50),
        Line("COMMERCIAL DRIVER LICENSE", 60, 70, 460, 100),
        Line("DL J1234 56789 01234", 265, 115, 530, 145),
        Line("CHIEF ADMINISTRATOR", 40, 135, 160, 150),
        Line("DOB 01-02-1980", 265, 150, 450, 175),
        Line("EXP 03-05-2030", 450, 180, 650, 205),
        Line("SAMPLE", 240, 210, 330, 235),
        Line("TAYLOR J", 240, 240, 340, 265),
        Line("GENDER M", 240, 360, 330, 380),
    ]
    first, last, _ = _pick_names(lines, "J12345678901234")
    assert (first, last) == ("Taylor", "Sample")


def test_label_words_are_not_names():
    from app.cdl_ocr import _pick_names

    first, last, _ = _pick_names(_lines("DL J1234 56789 01234", "SEX F", "EYES BRO", "ORGAN DONOR"), "J12345678901234")
    assert (first, last) == (None, None)


def test_front_ocr_tiny_labels_new_jersey():
    img = Image.new("RGB", (1012, 638), (236, 240, 232))
    d = ImageDraw.Draw(img)
    d.text((30, 20), "NEW JERSEY", font=_font(40), fill=(20, 60, 140))
    d.rectangle((40, 110, 300, 440), fill=(150, 160, 175))
    rows = [("4d DLN", "J6697 66800 03751"), ("1", "SAMPLE"), ("2", "TAYLOR J"), ("4b EXP", "03/05/2030"), ("3 DOB", "07/04/1991")]
    for i, (label, value) in enumerate(rows):
        y = 110 + i * 60
        d.text((330, y + 12), label, font=_font(11, False), fill=(120, 120, 120))  # tiny label
        d.text((330 + 9 * len(label) + 8, y), value, font=_font(32), fill="black")
    r = scan_cdl(_to_bytes(img.filter(ImageFilter.GaussianBlur(0.6)), "JPEG", quality=85), "image/jpeg", "NJ")
    assert (r.first_name, r.last_name, r.cdl_number, str(r.cdl_expiry)) == ("Taylor", "Sample", "J66976680003751", "2030-03-05")


def test_scan_endpoint(client, auth):
    png = _to_bytes(_barcode_card(), "PNG")
    res = client.post("/api/drivers/scan-cdl", headers=auth, data={"state": "tx"}, files={"file": ("back.png", png, "image/png")})
    assert res.status_code == 200 and res.json()["cdl_number"] == "T1234567"
    bad = client.post("/api/drivers/scan-cdl", headers=auth, data={"state": "ZZ"}, files={"file": ("back.png", png, "image/png")})
    assert bad.status_code == 422
    states = client.get("/api/drivers/cdl-states", headers=auth).json()
    assert len(states) == 51 and {"code": "TX", "name": "Texas"} in states
    assert client.post("/api/drivers/scan-cdl", files={"file": ("back.png", png, "image/png")}).status_code == 401


# ---------- Address ----------

def test_barcode_address():
    r = parse_aamva(AAMVA.replace("DAG123 MAIN ST\n", "DAG123 MAIN ST\nDAHAPT 4B\n"))
    assert (r.address_street, r.address_city, r.address_state, r.address_zip) == ("123 Main St Apt 4B", "Austin", "TX", "78701")


def test_front_ocr_address():
    title, fields, _ = FRONTS["TX"]  # address printed on one line: "123 MAIN ST, AUSTIN, TX 78701"
    r = scan_cdl(_to_bytes(_front(title, fields), "JPEG", quality=85), "image/jpeg", "TX")
    assert (r.address_street, r.address_city, r.address_state, r.address_zip) == ("123 Main St", "Austin", "TX", "78701")


@pytest.mark.parametrize("texts,want", [
    (("1 DOE", "2 JANE", "8 4500 N OAK AVE APT 2", "SAINT LOUIS MO 63I01-1234"),
     ("4500 N Oak Ave Apt 2", "Saint Louis", "MO", "63101-1234")),   # 2 lines, OCR read 1 as I
    (("PO BOX 12", "TRENTON, NJ 08601"), ("PO Box 12", "Trenton", "NJ", "08601")),
    (("JONESBORO,LA71268-0000",), (None, "Jonesboro", "LA", "71268")),         # no spaces, "-0000" dropped
    (("DOB 01/02/1985", "EXP 01/02/2030"), (None, None, None, None)),
])
def test_address_lines(texts, want):
    from app.cdl_ocr import _pick_address

    assert _pick_address(_lines(*texts)) == want


def test_driver_address_saved(client, auth):
    body = {"first_name": "Jane", "last_name": "Doe", "address_street": "123 Main St", "address_city": "Austin",
            "address_state": "tx", "address_zip": "78701"}
    res = client.post("/api/drivers", headers=auth, json=body)
    assert res.status_code == 201, res.text
    assert (res.json()["address_state"], res.json()["address_zip"]) == ("TX", "78701")


def test_old_database_gets_new_columns(tmp_path):
    from sqlalchemy import create_engine, inspect, text

    from app.db_upgrade import add_missing_columns

    engine = create_engine(f"sqlite:///{tmp_path}/old.db")
    with engine.begin() as conn:  # a drivers table from before the address fields existed
        conn.execute(text("CREATE TABLE drivers (id INTEGER PRIMARY KEY, company_id INTEGER, first_name TEXT, "
                          "last_name TEXT, status TEXT, created_at TIMESTAMP)"))
    add_missing_columns(engine)
    columns = {c["name"] for c in inspect(engine).get_columns("drivers")}
    assert {"address_street", "address_city", "address_state", "address_zip", "cdl_number"} <= columns


def test_address_split_into_pieces():
    """OCR returns one printed line as several pieces on the same row (Louisiana card)."""
    from app.cdl_ocr import Line, _pick_address

    rows = [[("HARRIS", 300, 340)], [("417 BEECH", 300, 440), ("SPRGS RD", 450, 570)],
            [("JONESBORO, LA", 300, 500), ("71268-0000", 510, 650)]]
    lines = [Line(t, x0, i * 40, x1, i * 40 + 30) for i, row in enumerate(rows) for t, x0, x1 in row]
    assert _pick_address(lines) == ("417 Beech Sprgs Rd", "Jonesboro", "LA", "71268")
