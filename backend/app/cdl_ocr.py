"""Read the FRONT of a driver license with local OCR (RapidOCR), using the issuing state's rules.

Most US cards follow the AAMVA card design, where printed fields carry numbered labels:
    1 = family name, 2 = given names, 3 DOB, 4a ISS, 4b EXP, 4d DLN (license number), 9 CLASS
We read all text on the card, then pick values by label and by the state's number format.
"""

import logging
import re
import threading
from dataclasses import dataclass
from datetime import date

import numpy as np
from PIL import Image

from .cdl_states import STATE_NAMES, STATES, match_license_number
from .schemas import CdlScanOut

log = logging.getLogger("fleetshield.cdl")

_engine = None
_engine_lock = threading.Lock()


def _get_engine():
    """Load the OCR models once (takes several seconds), then reuse them."""
    global _engine
    with _engine_lock:
        if _engine is None:
            from rapidocr import ModelType, OCRVersion, RapidOCR

            _engine = RapidOCR(
                params={
                    "Global.log_level": "warning",
                    # The PP-OCRv4 mobile detector is ~4x faster than the default on small CPUs
                    # and reads printed card text just as well.
                    "Det.ocr_version": OCRVersion.PPOCRV4,
                    "Det.model_type": ModelType.MOBILE,
                }
            )
        return _engine


def warm_up() -> None:
    """Load models in the background at startup so the first scan isn't slow."""
    try:
        _get_engine()(np.full((64, 256, 3), 255, dtype=np.uint8))
        log.info("CDL scan: OCR engine ready")
    except Exception:  # never break startup because of OCR
        log.exception("CDL scan: OCR engine failed to load; front-side reading is unavailable")


# ---------- OCR ----------

@dataclass
class Line:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def height(self) -> float:
        return self.y1 - self.y0


def _ocr_lines(img: Image.Image) -> list[Line]:
    copy = img.copy()
    copy.thumbnail((1600, 1600))  # enough detail for card text, keeps OCR fast
    result = _get_engine()(np.asarray(copy.convert("RGB")))
    lines = []
    for box, text in zip(result.boxes if result.boxes is not None else [], result.txts or []):
        xs, ys = [p[0] for p in box], [p[1] for p in box]
        lines.append(Line(text.strip().upper(), min(xs), min(ys), max(xs), max(ys)))
    lines.sort(key=lambda l: ((l.y0 + l.y1) / 2 // max(l.height * 0.6, 1), l.x0))  # rows, then left to right
    return lines


# ---------- Picking values ----------

_DATE_RE = re.compile(r"(\d{1,2})[/\-. ](\d{1,2})[/\-. ](\d{4}|\d{2})")
# One or more labels in a row, e.g. "4d DLN", "DL NO.", "LIC#"
_NUMBER_LABEL_RE = re.compile(
    r"(?:(?:\b4D\b|\bDLN\b|\bDL\b|\bID\b|\bLIC(?:ENSE)?\b|\bLIC#|\bNO\b|\bNUMBER\b|\bCDL\b|#)[\s.:#]*)+"
)
_WHOLE_DATE_RE = re.compile(r"\s*\d{1,2}[/\-. ]\d{1,2}[/\-. ](?:\d{4}|\d{2})\s*")
# Lines with these labels hold other values; their numbers are never the license number.
_OTHER_LABELS_RE = re.compile(r"\b(DD|DOB|EXP|ISS|HGT|WGT|SEX|EYES|HAIR|REST|END|CLASS|AUDIT|DONOR|VETERAN|4A|4B|3|5|15|16|17|18)\b")
_STOPWORDS = {
    "DRIVER", "DRIVERS", "LICENSE", "LICENCE", "COMMERCIAL", "USA", "CDL", "CLASS", "DONOR", "VETERAN",
    "REAL", "ID", "NOT", "FOR", "FEDERAL", "IDENTIFICATION", "PURPOSES", "STATE", "OF", "THE", "CARD",
    "ORGAN", "NONE", "DUPLICATE", "UNDER", "MINOR", "SAMPLE", "OPERATOR", "CHAUFFEUR",
} | {w for name in STATE_NAMES for w in name.split()}

_FIX_FOR_DATES = str.maketrans({"O": "0", "Q": "0", "I": "1", "L": "1", "S": "5", "B": "8"})


def _dates(text: str) -> list[date]:
    found = []
    # Repair OCR letter/digit mixups only inside date-like runs.
    candidate = re.sub(r"[0-9OQILSB]{1,2}[/\-.][0-9OQILSB]{1,2}[/\-.][0-9OQILSB]{2,4}",
                       lambda m: m.group(0).translate(_FIX_FOR_DATES), text)
    for m in _DATE_RE.finditer(candidate):
        mm, dd, yy = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if yy < 100:
            yy += 2000
        try:
            found.append(date(yy, mm, dd))
        except ValueError:
            continue
    return found


def _pick_expiry(lines: list[Line]) -> date | None:
    labeled, all_dates = [], []
    for i, line in enumerate(lines):
        ds = _dates(line.text)
        all_dates += ds
        if re.search(r"\bEXP|\b4B\b|EXPIRES", line.text):
            # The date may be on the same line or just below the label.
            labeled += ds or (_dates(lines[i + 1].text) if i + 1 < len(lines) else [])
    if labeled:
        return max(labeled)
    # No label read: the expiry is the latest date on the card (DOB and issue date are earlier).
    plausible = [d for d in all_dates if d.year >= date.today().year - 1]
    return max(plausible) if plausible else None


def _pick_number(lines: list[Line], state: str | None) -> str | None:
    best: tuple[int, str] | None = None

    def consider(raw: str, labeled: bool) -> None:
        nonlocal best
        if _WHOLE_DATE_RE.fullmatch(raw):  # a date, not a number ("S530-421-79-123-0" is not a date)
            return
        fit = match_license_number(raw, state)
        if not fit:
            return
        number, repairs = fit
        if repairs > max(1, len(number) // 4):  # too many guesses: not trustworthy
            return
        score = repairs * 2 - (5 if labeled else 0) - min(len(number), 12) // 4
        if best is None or score < best[0]:
            best = (score, number)

    for i, line in enumerate(lines):
        label = _NUMBER_LABEL_RE.search(line.text)
        if label:
            rest = line.text[label.end():].strip()
            if rest:
                consider(rest, True)  # numbers printed with spaces: "123 456 789"
                consider(rest.split()[0], True)
            elif i + 1 < len(lines):  # value printed under the label
                consider(lines[i + 1].text, True)
                consider(lines[i + 1].text.split()[0] if lines[i + 1].text else "", True)
        if not _OTHER_LABELS_RE.search(line.text):
            consider(line.text, False)  # whole line: numbers printed in groups
            for token in line.text.split():
                consider(token, False)
    return best[1] if best else None


def _clean_name(value: str) -> str | None:
    value = re.sub(r"[^A-Z' \-]", "", value).strip(" -'")
    if len(value) < 2 or value in _STOPWORDS:
        return None
    return re.sub(r"[A-Z]+", lambda m: m.group(0).capitalize(), value)


def _pick_names(lines: list[Line]) -> tuple[str | None, str | None, bool]:
    """Return (first, last, labeled). Uses the "1"/"2" (or LN/FN) labels when present."""
    first = last = None
    for line in lines:
        t = line.text
        if last is None and (m := re.match(r"^(?:1|LN|LAST NAME|FAMILY NAME)\b[\s.:]*([A-Z][A-Z' \-]+)$", t) or
                             re.match(r"^1([A-Z][A-Z' \-]{1,})$", t)):
            last = _clean_name(m.group(1))
        elif first is None and (m := re.match(r"^(?:2|FN|FIRST NAME|GIVEN NAMES?)\b[\s.:]*([A-Z][A-Z' \-]+)$", t) or
                                re.match(r"^2([A-Z][A-Z' \-]{1,})$", t)):
            given = _clean_name(m.group(1))
            first = given.split()[0] if given else None
    if first or last:
        return first, last, True

    # "SMITH, JOHN PAUL" style
    for line in lines:
        m = re.match(r"^([A-Z' \-]{2,}),\s*([A-Z' \-]{2,})$", line.text)
        if m and m.group(2).strip()[:2] not in STATES:
            last, given = _clean_name(m.group(1)), _clean_name(m.group(2))
            if last and given:
                return given.split()[0], last, False
    return None, None, False


def _pick_class(lines: list[Line]) -> str | None:
    for i, line in enumerate(lines):
        m = re.search(r"\bCLASS\b[\s.:]*([ABCD]M?)\b", line.text) or re.match(r"^9\s+([ABC])\b", line.text)
        if m:
            return m.group(1)
        if re.fullmatch(r"(?:9\s*)?CLASS[\s.:]*", line.text):
            # Label and value read as separate pieces: the value is a lone letter nearby.
            for j in (i - 1, i + 1, i - 2, i + 2):
                if 0 <= j < len(lines) and re.fullmatch(r"[ABCD]M?", lines[j].text):
                    return lines[j].text
    return None


def _pick_state(lines: list[Line]) -> str | None:
    for line in lines[:6]:  # the state name is printed at the top
        for name, code in STATE_NAMES.items():
            if name in line.text:
                return code
    return None


# ---------- Entry point ----------

def _read_once(img: Image.Image, state: str | None) -> CdlScanOut:
    lines = _ocr_lines(img)
    log.info("CDL scan: OCR read %d text lines", len(lines))
    card_state = _pick_state(lines)
    use_state = state or card_state
    first, last, labeled = _pick_names(lines)
    result = CdlScanOut(
        source="ocr",
        first_name=first,
        last_name=last,
        cdl_number=_pick_number(lines, use_state),
        cdl_state=use_state,
        cdl_expiry=_pick_expiry(lines),
        license_class=_pick_class(lines),
    )
    if state and card_state and card_state != state:
        result.warnings.append(f"The card looks like {STATES[card_state].name}, but you chose {STATES[state].name}.")
    if (first or last) and not labeled:
        result.warnings.append("The name was read without field labels. Make sure first and last name aren't swapped.")
    return result


def _filled(r: CdlScanOut) -> int:
    return sum(bool(v) for v in (r.first_name, r.last_name, r.cdl_number, r.cdl_expiry))


def read_front(img: Image.Image, state: str | None) -> CdlScanOut:
    """OCR the front of a card. Retries sideways if the photo was taken rotated."""
    best = _read_once(img, state)
    # A sideways photo can still yield a few fields, so retry turned whenever something is missing.
    if _filled(best) < 4:
        for angle in (90, 270):
            attempt = _read_once(img.rotate(angle, expand=True), state)
            if _filled(attempt) > _filled(best):
                best = attempt
            if _filled(best) == 4:
                break

    missing = [label for label, value in (
        ("license number", best.cdl_number), ("last name", best.last_name),
        ("first name", best.first_name), ("expiry date", best.cdl_expiry),
    ) if not value]
    best.warnings.insert(0, "Read from the front of the card with text recognition. Please check every field.")
    if missing:
        best.warnings.append(f"Couldn't find: {', '.join(missing)}. Please type {'it' if len(missing) == 1 else 'them'} in.")
    return best
