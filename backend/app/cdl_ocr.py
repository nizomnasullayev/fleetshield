"""Read the FRONT of a driver license with local OCR (RapidOCR), using the issuing state's rules.

Most US cards follow the AAMVA card design, where printed fields carry numbered labels:
    1 = family name, 2 = given names, 3 DOB, 4a ISS, 4b EXP, 4d DLN (license number), 9 CLASS
We read all text on the card, then pick values by label and by the state's number format.
"""

import logging
import re
import threading
import time
from dataclasses import dataclass
from datetime import date

import numpy as np
from PIL import Image

from .cdl_states import STATE_NAMES, STATES, match_license_number
from .config import settings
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

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def center_y(self) -> float:
        return (self.y0 + self.y1) / 2


def ocr_until(img: Image.Image, done, max_side: int = 1600, chunk: int = 8, det_side: int = 1280) -> list[Line]:
    """OCR a page top to bottom in small batches and stop as soon as `done(lines)` says so.

    Finding where text is takes a few seconds; *reading* each piece is the slow part on small
    CPUs (~0.2 s per piece). Documents like cab cards have the needed fields at the top and a
    long table below, so most of the table never has to be read.
    """
    from rapidocr.utils.process_img import get_rotate_crop_image

    copy = img.copy()
    copy.thumbnail((max_side, max_side))
    arr = np.asarray(copy.convert("RGB"))
    engine = _get_engine()
    started = time.monotonic()
    # Finding text boxes works fine on a smaller copy (faster); reading uses the sharper image.
    small = copy.copy()
    small.thumbnail((det_side, det_side))
    scale = copy.width / small.width
    det = engine(np.asarray(small.convert("RGB")), use_det=True, use_cls=False, use_rec=False)
    boxes = [] if det.boxes is None else [np.asarray(b, dtype=np.float32) * scale for b in det.boxes]
    found_at = time.monotonic()
    # Read in reading order: rows from the top, left to right inside a row.
    shells = _reading_order([
        Line(str(i), min(p[0] for p in b), min(p[1] for p in b), max(p[0] for p in b), max(p[1] for p in b))
        for i, b in enumerate(boxes)
    ])
    min_score = engine.cfg.Global.text_score
    lines: list[Line] = []
    read = 0
    for start in range(0, len(shells), chunk):
        batch = shells[start:start + chunk]
        crops = [get_rotate_crop_image(arr, np.array(boxes[int(s.text)], dtype=np.float32)) for s in batch]
        crops, _ = engine.cls_and_rotate(crops)  # turn upside-down text pieces (cheap)
        rec = engine.recognize_txt(crops)
        read += len(batch)
        for shell, text, score in zip(batch, rec.txts or [], rec.scores or []):
            if text.strip() and score >= min_score:
                lines.append(Line(text.strip().upper(), shell.x0, shell.y0, shell.x1, shell.y1))
        if done(_reading_order(lines)):
            break
    lines = _reading_order(lines)
    log.info("OCR on %dx%d: find text %.1fs, read %d of %d pieces %.1fs", copy.width, copy.height,
             found_at - started, read, len(boxes), time.monotonic() - found_at)
    if settings.cdl_debug:
        # Contains personal data: only for troubleshooting on your own machine.
        log.info("OCR (debug): lines %s", [l.text for l in lines])
    return lines


def _reading_order(lines: list[Line]) -> list[Line]:
    """Sort text top to bottom, grouping pieces whose vertical centers are close into one row
    (read left to right). Uses the typical text height so big and small text group consistently."""
    if not lines:
        return lines
    heights = sorted(l.height for l in lines)
    tolerance = heights[len(heights) // 2] * 0.5
    rows: list[list[Line]] = []
    for line in sorted(lines, key=lambda l: (l.y0 + l.y1) / 2):
        center = (line.y0 + line.y1) / 2
        if rows and abs(center - rows[-1][0].center_y) <= tolerance:
            rows[-1].append(line)
        else:
            rows.append([line])
    return [l for row in rows for l in sorted(row, key=lambda l: l.x0)]


def _looks_sideways(lines: list[Line]) -> bool:
    """Text on a straight card runs in wide boxes; on a sideways photo the boxes are tall."""
    long_lines = [l for l in lines if len(l.text) >= 4]
    if len(long_lines) < 3:
        return True  # almost nothing readable: worth trying turned
    tall = sum(1 for l in long_lines if l.height > l.width)
    return tall > len(long_lines) / 2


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
    "ORGAN", "NONE", "DUPLICATE", "UNDER", "MINOR", "OPERATOR", "CHAUFFEUR",
    # field labels and their short values
    "DLN", "DL", "LIC", "NO", "EXP", "ISS", "DOB", "DD", "SEX", "EYES", "EYE", "HAIR", "HGT", "WGT",
    "END", "ENDORSEMENTS", "REST", "RESTR", "RESTRICTIONS", "RSTR", "AUDIT", "TYPE", "COUNTY", "GENDER",
    # name suffixes, printed on their own line under the family name
    "JR", "SR", "II", "III", "IV",
    # signature captions of state officials, printed near the photo
    "CHIEF", "ADMINISTRATOR", "COMMISSIONER", "DIRECTOR", "SECRETARY", "REGISTRAR", "SIGNATURE",
    "BRO", "BLU", "BLK", "GRN", "HAZ", "GRY", "BLN", "RED", "SDY", "WHI", "MUL",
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


# The small "1"/"2" field labels are often misread: 1 -> I l | ! ;  2 -> Z
_LAST_LABEL = r"(?:1|LN|LAST NAME|FAMILY NAME|[IL|!](?=[\s.:]))"
_FIRST_LABEL = r"(?:2|FN|FIRST NAME|GIVEN NAMES?|Z(?=[\s.:]))"
_NAME = r"([A-Z][A-Z' \-]+)"


def _is_name_line(text: str) -> bool:
    words = text.split()
    return (
        bool(words)
        and re.fullmatch(r"[A-Z' \-]{2,}", text) is not None
        and len(words[0]) >= 2  # a middle initial may follow, but a name doesn't start with one
        and not any(w in _STOPWORDS for w in words)
    )


def _neighbor_name(lines: list[Line], idx: int, prefer_below: bool) -> str | None:
    """The name printed right above or below line `idx` (same column), skipping lone labels."""
    def scan(step: int) -> str | None:
        j = idx + step
        while 0 <= j < len(lines) and abs(j - idx) <= 2:
            text = lines[j].text
            if re.fullmatch(r"[12ILZ|!][\s.:]*", text):  # a lone (maybe misread) label
                j += step
                continue
            same_column = abs(lines[j].x0 - lines[idx].x0) < max(lines[idx].height * 3, 40)
            return _clean_name(text) if _is_name_line(text) and same_column else None
        return None

    order = (1, -1) if prefer_below else (-1, 1)
    for step in order:
        if name := scan(step):
            return name
    return None


def _pick_names(lines: list[Line], number: str | None) -> tuple[str | None, str | None, bool]:
    """Return (first, last, labeled). Uses the "1"/"2" (or LN/FN) labels when present."""
    first = last = None
    first_idx = last_idx = -1
    for i, line in enumerate(lines):
        t = line.text
        nxt = lines[i + 1].text if i + 1 < len(lines) else ""
        if last is None:
            m = re.match(rf"^{_LAST_LABEL}[\s.:]*{_NAME}$", t) or re.match(rf"^1{_NAME}$", t)
            if m:
                last, last_idx = _clean_name(m.group(1)), i
            elif re.fullmatch(rf"{_LAST_LABEL}[\s.:]*", t) and _is_name_line(nxt):  # label alone, name next
                last, last_idx = _clean_name(nxt), i + 1
            if last:
                continue
        if first is None:
            m = re.match(rf"^{_FIRST_LABEL}[\s.:]*{_NAME}$", t) or re.match(rf"^2{_NAME}$", t)
            given = None
            if m:
                given, first_idx = _clean_name(m.group(1)), i
            elif re.fullmatch(rf"{_FIRST_LABEL}[\s.:]*", t) and _is_name_line(nxt):
                given, first_idx = _clean_name(nxt), i + 1
            if given:
                first = given.split()[0]

    # Only one label was read: the other name is on the line next to it. Most states print
    # 1 (family) above 2 (given); some, like Georgia, print 2 above 1. Try the usual side first.
    if first and not last:
        last = _neighbor_name(lines, first_idx, prefer_below=False)
    elif last and not first:
        given = _neighbor_name(lines, last_idx, prefer_below=True)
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

    # No labels read at all: on AAMVA-style cards the family name and given names are the first
    # two all-letter lines after the license number, in the same text column (not by the photo).
    start, min_x = 0, None
    if number:
        for i, line in enumerate(lines):
            if number in re.sub(r"[^A-Z0-9]", "", line.text):
                start = i + 1
                card_width = max(l.x1 for l in lines) - min(l.x0 for l in lines)
                min_x = line.x0 - card_width * 0.12
                break
    names = [
        l.text for l in lines[start:]
        if _is_name_line(l.text) and (min_x is None or l.x0 >= min_x)
    ][:2]
    if len(names) == 2:
        last, given = _clean_name(names[0]), _clean_name(names[1])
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


# "AUSTIN, TX 78701", "123 MAIN ST, AUSTIN, TX 78701-1234" (label "8" = address on AAMVA cards)
_CITY_STATE_ZIP_RE = re.compile(
    r"^(?P<head>.*?[A-Z].*?)[\s,.]+(?P<st>[A-Z]{2})[\s,.]*(?P<zip>[0-9OQISB]{5})(?:[\s-]*(?P<plus4>[0-9OQISB]{4}))?$"
)
_ADDRESS_LABEL_RE = re.compile(r"^(?:8|ADDRESS|ADDR)[\s.:]+(?=\S)")
_STREET_RE = re.compile(r"^(?:\d+[A-Z]?|P\.?\s*O\.?\s*BOX)\s+\S")
_FIX_DIGITS = str.maketrans({"O": "0", "Q": "0", "I": "1", "S": "5", "B": "8"})


def _rows(lines: list[Line]) -> list[list[Line]]:
    """Group pieces (already in reading order) into rows of text printed side by side."""
    if not lines:
        return []
    heights = sorted(l.height for l in lines)
    tolerance = heights[len(heights) // 2] * 0.5
    rows: list[list[Line]] = [[lines[0]]]
    for line in lines[1:]:
        if abs(line.center_y - rows[-1][0].center_y) <= tolerance:
            rows[-1].append(line)
        else:
            rows.append([line])
    return rows


def _row_texts(row: list[Line]) -> list[str]:
    """OCR often splits one printed line into pieces ("JONESBORO, LA" + "71268-0000"):
    try each piece, neighbors joined, then the whole row."""
    texts = [l.text for l in row]
    texts += [f"{a.text} {b.text}" for a, b in zip(row, row[1:])]
    texts += [f"{a.text} {b.text} {c.text}" for a, b, c in zip(row, row[1:], row[2:])]
    if len(row) > 3:
        texts.append(" ".join(l.text for l in row))
    return [_ADDRESS_LABEL_RE.sub("", t).strip() for t in texts]


def _street_in(row: list[Line]) -> str | None:
    """A street line ("417 BEECH SPRGS RD"), joining pieces printed right next to each other."""
    for k, piece in enumerate(row):
        text = _ADDRESS_LABEL_RE.sub("", piece.text).strip()
        if not (_STREET_RE.match(text) or (re.fullmatch(r"\d+[A-Z]?", text) and k + 1 < len(row))):
            continue
        end = piece
        for nxt in row[k + 1:]:
            if nxt.x0 - end.x1 > max(end.height, 1) * 1.5:  # a gap: another column starts
                break
            text, end = f"{text} {nxt.text}", nxt
        if _STREET_RE.match(text):
            return text
    return None


def _pick_address(lines: list[Line]) -> tuple[str | None, str | None, str | None, str | None]:
    """Return (street, city, state, zip) from the holder's address lines."""
    from .cdl_scan import city_case, street_case  # shared formatting

    rows = _rows(lines)
    for r, row in enumerate(rows):
        for text in _row_texts(row):
            m = _CITY_STATE_ZIP_RE.match(text)
            if m and m.group("st") in STATES:
                break
        else:
            continue
        zip_code = m.group("zip").translate(_FIX_DIGITS)
        plus4 = (m.group("plus4") or "").translate(_FIX_DIGITS)
        if plus4 and plus4 != "0000":  # "-0000" means no ZIP+4
            zip_code += "-" + plus4
        head = m.group("head").strip(" ,.")
        street = city = None
        if "," in head:  # whole address on one line: "123 MAIN ST, AUSTIN"
            street, city = (p.strip() for p in head.rsplit(",", 1))
            if not _STREET_RE.match(street):
                street, city = None, head.replace(",", " ")
        elif _STREET_RE.match(head):
            street = head  # street and city run together without a comma; the city can't be split off
        else:
            city = head
        if street is None:
            # The street is printed just above the city line.
            for above in rows[max(0, r - 2):r][::-1]:
                if street := _street_in(above):
                    break
        return street_case(street), city_case(city), m.group("st"), zip_code
    return None, None, None, None


def _pick_state(lines: list[Line]) -> str | None:
    for line in lines[:6]:  # the state name is printed at the top
        for name, code in STATE_NAMES.items():
            if name in line.text:
                return code
    return None


# ---------- Entry point ----------

def _labeled_expiry(lines: list[Line]) -> bool:
    """An expiry label with a date on the same line or in the next few pieces (a header row like
    "LICENSE NO  CLASS  EXPIRATION DATE" has its values as separate pieces below it)."""
    for i, line in enumerate(lines):
        if re.search(r"\bEXP|\b4B\b|EXPIRES", line.text):
            if any(_dates(l.text) for l in lines[i:i + 4]):
                return True
    return False


def _read_card(img: Image.Image, state: str | None) -> list[Line]:
    """OCR the card from the top; stop one batch after every field we fill has been found.
    The bottom of most cards (sex, height, eyes, endorsements, restrictions, DD) is then skipped.
    The extra batch makes sure the lines just below the names were read before names are picked."""
    progress = {"extra": None}

    def done(lines: list[Line]) -> bool:
        if progress["extra"] is not None:
            return True
        number = _pick_number(lines, state or _pick_state(lines))
        first, last, _ = _pick_names(lines, number)
        if number and first and last and _labeled_expiry(lines) and _pick_address(lines)[2]:
            progress["extra"] = 0
        return False

    return ocr_until(img, done, max_side=1280, det_side=1280, chunk=6)


def _read_once(img: Image.Image, state: str | None) -> tuple[CdlScanOut, list[Line]]:
    lines = _read_card(img, state)
    card_state = _pick_state(lines)
    use_state = state or card_state
    number = _pick_number(lines, use_state)
    first, last, labeled = _pick_names(lines, number)
    street, city, address_state, zip_code = _pick_address(lines)
    result = CdlScanOut(
        address_street=street,
        address_city=city,
        address_state=address_state,
        address_zip=zip_code,
        source="ocr",
        first_name=first,
        last_name=last,
        cdl_number=number,
        cdl_state=use_state,
        cdl_expiry=_pick_expiry(lines),
        license_class=_pick_class(lines),
    )
    if state and card_state and card_state != state:
        result.warnings.append(f"The card looks like {STATES[card_state].name}, but you chose {STATES[state].name}.")
    if (first or last) and not labeled:
        result.warnings.append("The name was read without field labels. Make sure first and last name aren't swapped.")
    return result, lines


def _filled(r: CdlScanOut) -> int:
    return sum(bool(v) for v in (r.first_name, r.last_name, r.cdl_number, r.cdl_expiry))


def read_front(img: Image.Image, state: str | None) -> CdlScanOut:
    """OCR the front of a card. Retries turned only if the photo looks sideways."""
    started = time.monotonic()
    best, lines = _read_once(img, state)
    passes = 1
    if _filled(best) < 4 and _looks_sideways(lines):
        for angle in (90, 270):
            attempt, _ = _read_once(img.rotate(angle, expand=True), state)
            passes += 1
            if _filled(attempt) > _filled(best):
                best = attempt
            if _filled(best) >= 3:  # right way up now
                break
    log.info("CDL scan: OCR %d pass(es), %.1fs, found %d of 4 main fields",
             passes, time.monotonic() - started, _filled(best))

    missing = [label for label, value in (
        ("license number", best.cdl_number), ("last name", best.last_name),
        ("first name", best.first_name), ("expiry date", best.cdl_expiry),
    ) if not value]
    best.warnings.insert(0, "Read from the front of the card with text recognition. Please check every field.")
    if missing:
        best.warnings.append(f"Couldn't find: {', '.join(missing)}. Please type {'it' if len(missing) == 1 else 'them'} in.")
    return best
