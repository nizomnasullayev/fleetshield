"""Read a truck registration or IRP cab card (photo or PDF) to fill the truck form.

Registration layouts differ by state, so values are found by their printed labels
(PLATE, VIN, YEAR, MAKE, UNIT, EXPIRES...) wherever the value sits: after the label,
to its right, or under it (table-style headers).

1. PDF text: registrations downloaded from a state website usually contain real text.
   It is read exactly, no OCR needed.
2. Barcode: if any barcode on the page holds a VIN, it is used (exact).
3. OCR for photos and scans (same local engine as the CDL reader).
4. The VIN's check digit (9th character) proves it was read right; one misread character
   is repaired when only one fix makes the check digit work.
5. NHTSA's free VIN decoder fills make, model and year (only the VIN is sent; optional).
6. AI (optional): only if ANTHROPIC_API_KEY is set and fields are still missing.
"""

from __future__ import annotations

import calendar
import io
import logging
import re
import time
from datetime import date

import httpx
import pypdfium2 as pdfium
import zxingcpp
from PIL import Image, ImageOps
from pydantic import BaseModel

from .cdl_ocr import Line, _dates, _looks_sideways, _pick_state, _reading_order, ocr_until
from .cdl_states import STATE_NAMES, STATES
from .config import settings
from .schemas import RegistrationScanOut

log = logging.getLogger("fleetshield.registration")


class RegistrationReadError(Exception):
    """The file could not be read as a registration. The message is safe to show to users."""


# ---------- VIN ----------

_VIN_VALUES = {
    **{str(d): d for d in range(10)},
    "A": 1, "B": 2, "C": 3, "D": 4, "E": 5, "F": 6, "G": 7, "H": 8,
    "J": 1, "K": 2, "L": 3, "M": 4, "N": 5, "P": 7, "R": 9,
    "S": 2, "T": 3, "U": 4, "V": 5, "W": 6, "X": 7, "Y": 8, "Z": 9,
}
_VIN_WEIGHTS = (8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2)
_VIN_RE = re.compile(r"[A-HJ-NPR-Z0-9]{17}")
# Letters a VIN never has (I, O, Q) are always OCR mistakes for digits.
_VIN_ALWAYS = str.maketrans({"I": "1", "O": "0", "Q": "0"})
# Characters OCR often confuses; tried one at a time when the check digit fails.
_VIN_SWAPS = {"S": "5", "5": "S", "B": "8", "8": "B", "Z": "2", "2": "Z", "G": "6", "6": "G",
              "D": "0", "0": "D", "T": "7", "7": "T", "A": "4", "4": "A", "U": "V", "V": "U"}


def vin_valid(vin: str) -> bool:
    """North American VINs carry a check digit in position 9."""
    if not _VIN_RE.fullmatch(vin):
        return False
    total = sum(_VIN_VALUES[c] * w for c, w in zip(vin, _VIN_WEIGHTS))
    check = total % 11
    return vin[8] == ("X" if check == 10 else str(check))


# The last 4 characters of a VIN are always digits (49 CFR 565); letters there are misreads.
_TAIL_DIGITS = str.maketrans({"S": "5", "B": "8", "Z": "2", "G": "6", "D": "0", "T": "7", "A": "4", "L": "1"})


def _plausible(vin: str) -> bool:
    return vin[13:].isdigit() and vin[9] not in "UZ0"  # position 10 is the model year code


def _repair_vin(vin: str) -> str | None:
    """Fix misreads: letters in the all-digit tail, then one confused character if exactly
    one fix makes the check digit right."""
    vin = vin[:13] + vin[13:].translate(_TAIL_DIGITS)
    if vin_valid(vin):
        return vin
    fixes = set()
    for i, c in enumerate(vin):
        swap = _VIN_SWAPS.get(c)
        if swap:
            candidate = vin[:i] + swap + vin[i + 1:]
            if vin_valid(candidate) and _plausible(candidate):
                fixes.add(candidate)
    return fixes.pop() if len(fixes) == 1 else None


def _vin_candidates(text: str) -> list[str]:
    """17-character VIN-like strings in a piece of text (spaces and dashes inside are ignored)."""
    text = re.sub(r"\b(?:V\.?\s*I\.?\s*N\.?|VEHICLE\s+ID\w*(?:\s+(?:NO|NUMBER))?)\b[\s.:#]*", " ", text.upper())
    out = []
    for token in re.split(r"[^A-Z0-9 \-]+", text):
        compact = re.sub(r"[\s\-]", "", token)
        if 17 <= len(compact) <= 19:  # a VIN with a stray character or two around it
            for start in range(len(compact) - 16):
                out.append(compact[start:start + 17].translate(_VIN_ALWAYS))
        for word in token.split():
            if len(word) == 17:
                out.append(word.translate(_VIN_ALWAYS))
    return [c for c in dict.fromkeys(out) if _VIN_RE.fullmatch(c) and re.search(r"\d", c) and re.search(r"[A-Z]", c)]


def pick_vin(texts: list[str]) -> tuple[str | None, bool]:
    """Return (vin, check digit ok). Valid VINs win; then a VIN repaired by one character."""
    candidates = [c for t in texts for c in _vin_candidates(t)]
    for c in candidates:
        if vin_valid(c):
            return c, True
    for c in candidates:
        if fixed := _repair_vin(c):
            return fixed, True
    return (candidates[0], False) if candidates else (None, False)


_decoded: dict[str, dict] = {}  # VIN -> answer; a VIN's make/model/year never change


def decode_vin(vin: str) -> dict | None:
    """Make/model/year from NHTSA's free vPIC service. None if offline or unknown."""
    if vin in _decoded:
        return _decoded[vin]
    try:
        r = httpx.get(
            f"https://vpic.nhtsa.dot.gov/api/vehicles/DecodeVinValues/{vin}", params={"format": "json"}, timeout=8
        )
        row = r.json()["Results"][0]
    except Exception:  # offline, timeout, unexpected answer: the scan still works without it
        log.info("Registration scan: VIN decoder unavailable")
        return None
    make = re.sub(r"\s+TRUCKS?$", "", (row.get("Make") or "").strip(), flags=re.I)
    year = row.get("ModelYear") or ""
    answer = {
        "make": _nice_make(make) if make else None,
        "model": (row.get("Model") or "").strip() or None,
        "year": int(year) if year.isdigit() else None,
    }
    if len(_decoded) > 5000:
        _decoded.clear()
    _decoded[vin] = answer
    return answer


# ---------- Makes ----------

_MAKES = {
    "Freightliner": ["FREIGHTLINER", "FRHT", "FRTL", "FREI", "FRGT"],
    "International": ["INTERNATIONAL", "INTL", "INTE", "NAVISTAR", "NAVI"],
    "Kenworth": ["KENWORTH", "KENW", "KW", "KNWR"],
    "Peterbilt": ["PETERBILT", "PTRB", "PETE", "PETR"],
    "Volvo": ["VOLVO", "VOLV"],
    "Mack": ["MACK"],
    "Western Star": ["WESTERN STAR", "WSTR", "WEST"],
    "Hino": ["HINO"],
    "Isuzu": ["ISUZU", "ISU", "ISUZ"],
    "Ford": ["FORD"],
    "Chevrolet": ["CHEVROLET", "CHEV", "CHEVY"],
    "GMC": ["GMC"],
    "Dodge": ["DODGE", "DODG"],
    "Ram": ["RAM"],
    "Mitsubishi Fuso": ["MITSUBISHI", "MITS", "FUSO"],
    "Sterling": ["STERLING", "STER", "STRL"],
    "Autocar": ["AUTOCAR", "ATCR"],
    "Utility": ["UTILITY", "UTIL", "UTILI"],
    "Wabash": ["WABASH", "WABA", "WBSH"],
    "Great Dane": ["GREAT DANE", "GDAN", "GRDN", "GRTD"],
    "Hyundai Translead": ["HYUNDAI", "HYUN", "HYTR"],
    "Stoughton": ["STOUGHTON", "STOU", "STGH"],
    "Vanguard": ["VANGUARD", "VANG"],
    "Fontaine": ["FONTAINE", "FONT"],
    "Wilson": ["WILSON", "WILS"],
    "Fruehauf": ["FRUEHAUF", "FRUE"],
    "Manac": ["MANAC", "MANA"],
}
_MAKE_LOOKUP = {alias: name for name, aliases in _MAKES.items() for alias in aliases}


def _nice_make(make: str) -> str:
    upper = make.upper()
    for name, aliases in _MAKES.items():
        if upper in aliases or upper.startswith(name.upper()):
            return name
    return make.upper() if len(make) <= 3 else make.title()


def _find_make(text: str) -> str | None:
    upper = f" {re.sub(r'[^A-Z ]', ' ', text.upper())} "
    for alias in sorted(_MAKE_LOOKUP, key=len, reverse=True):
        if f" {alias} " in upper:
            return _MAKE_LOOKUP[alias]
    return None


# ---------- Dates ----------

_MONTHS = {m.upper(): i for i, m in enumerate(calendar.month_abbr) if m}
_MONTH_RE = r"(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[A-Z]*\.?"


def _last_day(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def _reg_dates(text: str) -> list[date]:
    """Dates in any common registration format. Month-only dates mean the month's last day."""
    t = text.upper()
    found = list(_dates(t))  # 12/31/2026, 12-31-26

    def add(make):
        try:
            found.append(make())
        except ValueError:  # e.g. month 13 from a misread
            pass

    for y, m, d in re.findall(r"\b(20\d{2})-(\d{2})-(\d{2})\b", t):
        add(lambda: date(int(y), int(m), int(d)))
    for mon, d, y in re.findall(rf"\b{_MONTH_RE}\s*(\d{{1,2}}),?\s*(\d{{4}})\b", t):
        add(lambda: date(int(y), _MONTHS[mon], int(d)))
    for d, mon, y in re.findall(rf"\b(\d{{1,2}})[\s\-]{_MONTH_RE}[\s\-](\d{{4}}|\d{{2}})\b", t):
        add(lambda: date(int(y) + (2000 if len(y) == 2 else 0), _MONTHS[mon], int(d)))
    for m, y in re.findall(r"(?<![\d/\-])(\d{1,2})[/\-](20\d{2})(?![/\-]?\d)", t):
        add(lambda: _last_day(int(y), int(m)))
    for mon, y in re.findall(rf"\b{_MONTH_RE}\s+(20\d{{2}})\b", t):
        add(lambda: _last_day(int(y), _MONTHS[mon]))
    return found


# ---------- Finding labeled values ----------

_LABEL_WORDS = {
    "PLATE", "PLATES", "LICENSE", "LIC", "TAG", "YEAR", "YR", "MAKE", "MODEL", "VIN", "UNIT", "NO", "NUMBER",
    "EXP", "EXPIRES", "EXPIRATION", "DATE", "BODY", "TYPE", "STYLE", "COLOR", "WEIGHT", "GVW", "GVWR", "FEE",
    "FEES", "OWNER", "NAME", "ADDRESS", "CLASS", "TITLE", "ISSUED", "ISSUE", "FUEL", "AXLES", "SEATS", "VALID",
    "THRU", "THROUGH", "REG", "REGISTRATION", "VEHICLE", "ID", "TO", "FROM", "COUNTY", "EMPTY", "GROSS",
    # cab card column headers
    "UNLADEN", "WGT", "WT", "LADEN", "DOCUMENT", "LESSOR", "REGISTRANT", "ACCT", "ACCOUNT", "FLEET",
    "SUPPLEMENT", "REGION", "CONTROL", "JUR", "JURISDICTION", "CARRIER", "USDOT", "DOT",
}

_PLATE_LABEL = re.compile(
    r"\b(?:LICENSE\s*PLATE|LIC(?:ENSE)?\.?\s*(?:PLATE|NO|NUMBER|#)|PLATE(?:\s*(?:NO|NUMBER|#))?|TAG(?:\s*(?:NO|NUMBER|#))?)\b\.?"
)
_UNIT_LABEL = re.compile(r"\bUNIT(?:\s*(?:NO|NUMBER|#))?\b\.?")
_MODEL_YEAR_LABEL = re.compile(r"\bMODEL\s*(?:YEAR|YR)\b\.?")
# A plain "YEAR" label, but not "REG YEAR" (the registration year, not the truck's)
_YEAR_LABEL = re.compile(r"^(?!.*\bREG\w*\.?\s*(?:YEAR|YR)\b).*?\b(?:YEAR|YR)\b\.?")
_MAKE_LABEL = re.compile(r"\bMAKE\b")
_EXPIRY_LABEL = re.compile(
    r"\b(?:EXP(?:IRES|IRATION)?(?:\s*DATE)?|VALID\s*(?:THRU|THROUGH|UNTIL|TO)|REG(?:ISTRATION)?\s*EXP\w*)\b"
)


def _labeled_values(lines: list[Line], label: re.Pattern):
    """Possible values for a label: after it, to its right, or under it."""
    for line in lines:
        m = label.search(line.text)
        if not m:
            continue
        rest = line.text[m.end():].strip(" :.#-")
        if rest:
            yield rest
        h = max(line.height, 1)
        right = sorted(
            (l for l in lines if l is not line and abs(l.center_y - line.center_y) < h * 0.6 and l.x0 >= line.x1 - h * 0.5),
            key=lambda l: l.x0,
        )
        if right:
            yield right[0].text
        below = sorted(
            (l for l in lines if l is not line and line.y1 - h * 0.3 <= l.y0 <= line.y1 + h * 2.5
             and min(l.x1, line.x1) - max(l.x0, line.x0) > -h),
            key=lambda l: (l.y0, abs((l.x0 + l.x1) / 2 - (line.x0 + line.x1) / 2)),
        )
        for b in below[:2]:
            yield b.text


def _first(lines, label, pick):
    for value in _labeled_values(lines, label):
        if (found := pick(value)) is not None:
            return found
    return None


def _year_from(text: str) -> int | None:
    for y in re.findall(r"(?<!\d)(19[89]\d|20\d{2})(?!\d)", text):
        if int(y) <= date.today().year + 1:
            return int(y)
    return None


def _token_value(text: str, vin: str | None, max_len: int) -> str | None:
    """A plate or unit number: 1-2 tokens, letters and digits, not a label/date/VIN."""
    if _reg_dates(text):
        return None
    tokens = [t for t in re.split(r"[\s:#]+", text.upper().strip()) if t and t not in _LABEL_WORDS]
    if not tokens:
        return None
    value = tokens[0]
    # "ABC 1234" printed with a space
    if len(tokens) > 1 and value.isalpha() and tokens[1].isalnum() and len(value + tokens[1]) <= max_len:
        value += tokens[1]
    value = value.strip(".-")
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9\-]{0,%d}" % (max_len - 1), value):
        return None
    if vin and value in vin and len(value) > 4:
        return None
    return value


def _plate_from(text: str, vin: str | None) -> str | None:
    value = _token_value(text, vin, 8)
    if not value or len(value) < 2 or not re.search(r"\d", value):
        return None
    if re.fullmatch(r"(19|20)\d{2}", value):  # a year, not a plate
        return None
    return value


def _unit_from(text: str, vin: str | None) -> str | None:
    value = _token_value(text, vin, 10)
    # Fleet unit numbers have digits ("101", "T-22"); an all-letter value is a neighboring header.
    return value if value and re.search(r"\d", value) else None


def _expiry_from(text: str) -> date | None:
    ds = [d for d in _reg_dates(text) if d.year >= 2000]
    return max(ds) if ds else None


def _pick_plate_state(lines: list[Line]) -> str | None:
    if state := _pick_state(lines):
        return state
    for line in lines:
        m = re.search(r"STATE OF ([A-Z ]+)", line.text)
        if m:
            for name, code in STATE_NAMES.items():
                if m.group(1).strip().startswith(name):
                    return code
    return None


# ---------- Reading ----------

def _pdf_text_lines(pdf: pdfium.PdfDocument) -> list[Line]:
    """Text pieces with positions from a digital (not scanned) PDF. Empty for scans."""
    lines: list[Line] = []
    for index in range(min(len(pdf), 2)):
        page = pdf[index]
        height = page.get_height()
        textpage = page.get_textpage()
        for i in range(textpage.count_rects()):
            left, bottom, right, top = textpage.get_rect(i)
            text = textpage.get_text_bounded(left, bottom, right, top).strip()
            if text:
                offset = index * (height + 50)
                lines.append(Line(re.sub(r"\s+", " ", text).upper(), left, offset + height - top,
                                  right, offset + height - bottom))
        if sum(len(l.text) for l in lines) >= 40:
            break
    return _reading_order(lines) if sum(len(l.text) for l in lines) >= 40 else []


def _load(data: bytes, content_type: str) -> tuple[list[Image.Image], list[Line]]:
    try:
        if content_type == "application/pdf":
            pdf = pdfium.PdfDocument(data)
            text_lines = _pdf_text_lines(pdf)
            images = [pdf[i].render(scale=200 / 72).to_pil().convert("RGB") for i in range(min(len(pdf), 2))]
            return images, text_lines
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
        return [img.convert("RGB")], []
    except Exception as exc:
        raise RegistrationReadError("This file could not be opened as an image or PDF.") from exc


def _barcode_texts(images: list[Image.Image]) -> list[str]:
    texts = []
    for img in images:
        for result in zxingcpp.read_barcodes(img):
            texts.append(bytes(result.bytes).decode("latin-1"))
    return texts


def _fields(lines: list[Line]) -> dict:
    texts = [l.text for l in lines]
    labeled_vin_texts = list(_labeled_values(lines, re.compile(r"\b(?:VIN|V\.I\.N\.?|VEHICLE ID\w*)\b")))
    vin, ok = pick_vin(labeled_vin_texts + texts)
    plate = _first(lines, _PLATE_LABEL, lambda t: _plate_from(t, vin))
    expiry = _first(lines, _EXPIRY_LABEL, _expiry_from)
    if expiry is None:  # no label read: the latest believable date on the page
        today = date.today()
        ds = [d for t in texts for d in _reg_dates(t) if today.year - 1 <= d.year <= today.year + 3]
        expiry = max(ds) if ds else None
    return {
        "vin": vin,
        "vin_valid": ok,
        "plate_number": plate,
        "unit_number": _first(lines, _UNIT_LABEL, lambda t: _unit_from(t, vin)),
        "year": _first(lines, _MODEL_YEAR_LABEL, _year_from) or _first(lines, _YEAR_LABEL, _year_from),
        "make": _first(lines, _MAKE_LABEL, _find_make) or _find_make(" ".join(texts)),
        "model": None,  # model names are too varied to read reliably; the VIN decoder gives them
        "plate_state": _pick_plate_state(lines),
        "registration_expiry": expiry,
    }


def _score(f: dict) -> int:
    return (2 if f["vin_valid"] else int(bool(f["vin"]))) + sum(
        bool(f[k]) for k in ("plate_number", "registration_expiry", "year", "make")
    )


def _has_main_fields(lines: list[Line]) -> bool:
    f = _fields(lines)
    labeled_expiry = _first(lines, _EXPIRY_LABEL, _expiry_from) is not None
    return bool(f["vin_valid"] and f["plate_number"] and labeled_expiry)


def _read_page(img: Image.Image) -> list[Line]:
    """OCR from the top and stop one batch after VIN, plate and expiry are found (that batch
    catches unit/year/make printed next to them). The rest of the page, like a cab card's
    weight table, is skipped. Pages missing one of those fields are read to the end."""
    state = {"extra": None}

    def done(lines: list[Line]) -> bool:
        if state["extra"] is not None:
            return True
        if _has_main_fields(lines):
            state["extra"] = 0
        return False

    return ocr_until(img, done, max_side=1600)  # registrations are pages with small print


def _ocr_fields(img: Image.Image) -> dict:
    lines = _read_page(img)
    best = _fields(lines)
    if _score(best) < 4 and _looks_sideways(lines):
        for angle in (90, 270):
            attempt = _fields(_read_page(img.rotate(angle, expand=True)))
            if _score(attempt) > _score(best):
                best = attempt
            if _score(best) >= 4:
                break
    return best


# ---------- AI fallback ----------

class _AiRegistration(BaseModel):
    is_vehicle_registration: bool
    vin: str | None
    plate_number: str | None
    plate_state: str | None
    unit_number: str | None
    year: int | None
    make: str | None
    model: str | None
    expiry_date: str | None


_AI_PROMPT = """This image should show a US vehicle registration or an IRP cab card for a truck or trailer.
Read the printed fields and return them.
- vin: the 17-character vehicle identification number, exactly as printed.
- plate_number / plate_state (2-letter code): the license plate.
- unit_number: the fleet unit number, if printed (cab cards often have one).
- year / make / model: the vehicle.
- expiry_date: when the registration expires, YYYY-MM-DD (use the last day of the month if only month/year is printed).
Use null for any field you cannot read with confidence; do not guess.
If the image is not a vehicle registration or cab card, set is_vehicle_registration to false."""


def _read_with_ai(images: list[Image.Image]) -> dict | None:
    import anthropic

    from .cdl_scan import _to_jpeg_b64

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key, timeout=60.0)
    content: list[dict] = [
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": _to_jpeg_b64(img)}}
        for img in images
    ]
    content.append({"type": "text", "text": _AI_PROMPT})
    try:
        response = client.beta.messages.parse(
            model=settings.anthropic_model,
            max_tokens=16000,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": content}],
            output_format=_AiRegistration,
        )
    except anthropic.APIError as exc:
        log.error("Claude API error while reading a registration: %s", type(exc).__name__)
        return None
    if response.stop_reason == "refusal" or response.parsed_output is None:
        return None
    d = response.parsed_output
    if not d.is_vehicle_registration:
        raise RegistrationReadError("This doesn't look like a vehicle registration or cab card.")
    expiry = None
    try:
        expiry = date.fromisoformat(d.expiry_date) if d.expiry_date else None
    except ValueError:
        pass
    vin = re.sub(r"[^A-Z0-9]", "", (d.vin or "").upper()) or None
    state = (d.plate_state or "").strip().upper()
    return {
        "vin": vin,
        "vin_valid": bool(vin and vin_valid(vin)),
        "plate_number": re.sub(r"\s+", "", d.plate_number or "").upper() or None,
        "plate_state": state if state in STATES else None,
        "unit_number": (d.unit_number or "").strip() or None,
        "year": d.year,
        "make": _nice_make(d.make) if d.make else None,
        "model": (d.model or "").strip() or None,
        "registration_expiry": expiry,
    }


# ---------- Entry point ----------

_FIELD_NAMES = {
    "vin": "VIN", "plate_number": "plate number", "registration_expiry": "expiry date",
}


def scan_registration(data: bytes, content_type: str) -> RegistrationScanOut:
    started = time.monotonic()
    images, text_lines = _load(data, content_type)
    source = "ocr"
    warnings: list[str] = []

    if text_lines:
        fields = _fields(text_lines)
        warnings.append("Read from the text in the PDF. Please check every field.")
    else:
        fields = None

    # A VIN barcode is exact; use it when the text didn't give a valid VIN.
    if not (fields and fields["vin_valid"]):
        barcode_vin, ok = pick_vin(_barcode_texts(images))
        if ok:
            source = "barcode"
            if fields is None:
                fields = _ocr_fields(images[0])
                warnings.append("VIN read from the barcode; other fields with text recognition. Please check them.")
            fields.update(vin=barcode_vin, vin_valid=True)

    if fields is None:
        try:
            fields = _ocr_fields(images[0])
        except Exception:
            log.exception("Registration scan: OCR failed")
            fields = {k: None for k in ("vin", "plate_number", "unit_number", "year", "make", "model",
                                        "plate_state", "registration_expiry")} | {"vin_valid": False}
        warnings.append("Read with text recognition. Please check every field.")

    missing_main = not (fields["vin_valid"] and fields["plate_number"] and fields["registration_expiry"])
    if missing_main and settings.anthropic_api_key:
        ai = _read_with_ai(images)
        if ai:
            found_before = _score(fields)
            # AI only fills what is missing (and replaces a VIN whose check digit failed).
            filled = [k for k, v in ai.items() if v and k != "vin_valid" and not fields.get(k)]
            if ai["vin_valid"] and not fields["vin_valid"]:
                filled.append("vin")
                fields["vin_valid"] = True
            for k in set(filled):
                fields[k] = ai[k]
            if filled:
                source = "ai" if found_before == 0 else source
                warnings.append("Some fields were read by AI. Please double-check them.")

    if fields["vin_valid"] and settings.vin_lookup:
        decoded = decode_vin(fields["vin"])
        if decoded:
            for k in ("make", "model", "year"):
                if decoded[k]:
                    fields[k] = decoded[k]

    if not any(fields[k] for k in ("vin", "plate_number", "registration_expiry", "unit_number")):
        raise RegistrationReadError(
            "We couldn't read this registration. Use a sharp, well-lit photo or the PDF from the state, "
            "taken straight on without glare."
        )

    if fields["vin"] and not fields["vin_valid"]:
        warnings.append("The VIN's check digit doesn't match, so a character may be misread. Compare it with the card.")
    missing = [name for key, name in _FIELD_NAMES.items() if not fields[key]]
    if missing:
        warnings.append(f"Couldn't find: {', '.join(missing)}. Please type {'it' if len(missing) == 1 else 'them'} in.")
    log.info("Registration scan: %s, %.1fs, VIN %s, plate %s, expiry %s", source, time.monotonic() - started,
             "valid" if fields["vin_valid"] else ("unchecked" if fields["vin"] else "missing"),
             "found" if fields["plate_number"] else "missing", "found" if fields["registration_expiry"] else "missing")

    return RegistrationScanOut(source=source, warnings=warnings, **fields)
