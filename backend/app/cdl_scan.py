"""Read a CDL (commercial driver's license) from an uploaded photo or PDF.

1. Barcode (back of the card). Every US/Canadian license has a PDF417 barcode holding
   the license data in the AAMVA standard format. Decoded locally: free and exact.
2. Text recognition (front of the card). Local OCR, guided by the issuing state's
   license number format (see cdl_ocr.py and cdl_states.py). Free, stays on the server.
3. AI (optional). If OCR comes up short and ANTHROPIC_API_KEY is set, Claude reads the
   card. Off when no key is set.
"""

import base64
import io
import logging
import re
import time
from datetime import date

import pypdfium2 as pdfium
import zxingcpp
from PIL import Image, ImageFilter, ImageOps
from pydantic import BaseModel

from .cdl_ocr import read_front
from .config import settings
from .schemas import CdlScanOut

log = logging.getLogger("fleetshield.cdl")


class CdlReadError(Exception):
    """The file could not be read as a CDL. The message is safe to show to users."""


# ---------- Images ----------

def _load_images(data: bytes, content_type: str) -> list[Image.Image]:
    try:
        if content_type == "application/pdf":
            pdf = pdfium.PdfDocument(data)
            # A scan usually has front and back on page 1 or pages 1-2.
            return [pdf[i].render(scale=300 / 72).to_pil().convert("RGB") for i in range(min(len(pdf), 2))]
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img)  # respect phone camera rotation
        return [img.convert("RGB")]
    except Exception as exc:  # corrupt or unsupported file
        raise CdlReadError("This file could not be opened as an image or PDF.") from exc


# ---------- Barcode ----------

def _resized(img: Image.Image, longest: int) -> Image.Image:
    scale = longest / max(img.size)
    return img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)


def _variants(img: Image.Image):
    """Versions of one photo to try, cheapest first.

    Real phone photos have glare, blur, low contrast, and a barcode that is either tiny
    (whole card in a big photo) or huge. Each variant fixes one of those.
    """
    yield "original", img
    gray = ImageOps.autocontrast(img.convert("L"), cutoff=1)
    yield "gray+contrast", gray
    longest = max(img.size)
    for target in (2500, 1800, 1200):  # big photos: shrink so the barcode fits the decoder's search
        if longest > target * 1.2:
            yield f"gray@{target}", _resized(gray, target)
    if longest < 1600:  # small images: enlarge so the thin PDF417 bars are wide enough
        yield "gray@2x", _resized(gray, longest * 2)
    yield "sharpened", gray.filter(ImageFilter.UnsharpMask(radius=2, percent=180, threshold=3))


_BINARIZERS = (zxingcpp.Binarizer.LocalAverage, zxingcpp.Binarizer.GlobalHistogram)


def _find_barcode_text(images: list[Image.Image], thorough: bool = True) -> tuple[str | None, bool]:
    """Return (AAMVA text or None, whether a damaged/unreadable PDF417 was seen).

    thorough=False makes one quick pass (well under a second). It reads clear barcodes and
    tells us whether there is any barcode at all, so a front photo doesn't pay for all the retries.
    """
    seen_damaged = False
    started = time.monotonic()
    deadline = started + 12  # don't let one bad photo tie up the server
    for page, img in enumerate(images):
        variants = list(_variants(img)) if thorough else [("original", img)]
        for name, variant in variants:
            for binarizer in _BINARIZERS if thorough else _BINARIZERS[:1]:
                if time.monotonic() > deadline:
                    log.info("CDL scan: gave up after time limit")
                    return None, seen_damaged
                results = zxingcpp.read_barcodes(
                    variant,
                    formats=zxingcpp.BarcodeFormat.PDF417,
                    binarizer=binarizer,
                    try_denoise=thorough,
                    return_errors=True,
                )
                for result in results:
                    if result.error:
                        seen_damaged = True
                        continue
                    # Use the raw bytes: .text may show line breaks as "<LF>" escapes.
                    text = bytes(result.bytes).decode("latin-1")
                    if "ANSI" in text or "AAMVA" in text or "DAQ" in text:
                        log.info("CDL scan: barcode read (page %d, %s, %s)", page + 1, name, binarizer.name)
                        return text, seen_damaged
                    log.info("CDL scan: found a PDF417 that is not license data (page %d)", page + 1)
    log.info(
        "CDL scan: no license barcode (%s search, %.1fs) in %d image(s), sizes %s, damaged barcode seen: %s",
        "full" if thorough else "quick", time.monotonic() - started,
        len(images), [im.size for im in images], seen_damaged,
    )
    return None, seen_damaged


_LINE_RE = re.compile(r"(?:^|DL|ID)(D[A-Z]{2})(.*)$")


def _parse_fields(text: str) -> dict[str, str]:
    """Split AAMVA data into {element_id: value}, e.g. {"DCS": "SMITH"}."""
    fields: dict[str, str] = {}
    for segment in re.split(r"[\n\r\x1e]+", text):
        m = _LINE_RE.search(segment.strip())
        if m and m.group(1) not in fields:
            fields[m.group(1)] = m.group(2).strip()
    return fields


def _parse_date(value: str | None, canadian: bool) -> date | None:
    digits = re.sub(r"\D", "", value or "")
    if len(digits) != 8:
        return None
    # US cards use MMDDCCYY, Canadian cards use CCYYMMDD. Try the expected one first.
    us = (digits[4:8], digits[0:2], digits[2:4])
    ca = (digits[0:4], digits[4:6], digits[6:8])
    for y, m, d in ([ca, us] if canadian else [us, ca]):
        try:
            return date(int(y), int(m), int(d))
        except ValueError:
            continue
    return None


def _name_case(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip().strip(",")
    if not value or value.upper() in {"NONE", "UNAVL", "UNAVAILABLE"}:
        return None
    # SMITH -> Smith, O'NEIL -> O'Neil, SMITH-JONES -> Smith-Jones
    return re.sub(r"[A-Za-z]+", lambda m: m.group(0).capitalize(), value)


def clean_zip(value: str | None) -> str | None:
    """"787010000  " -> "78701", "787011234" -> "78701-1234", Canadian "K1A0B1" stays."""
    value = re.sub(r"[\s-]", "", (value or "").upper())
    if re.fullmatch(r"\d{9}", value):
        return value[:5] if value[5:] == "0000" else f"{value[:5]}-{value[5:]}"
    if re.fullmatch(r"\d{5}", value) or re.fullmatch(r"[A-Z]\d[A-Z]\d[A-Z]\d", value):
        return value
    return None


def street_case(value: str | None) -> str | None:
    """"123 MAIN ST APT 4B" -> "123 Main St Apt 4B" (unit letters stay as printed)."""
    value = re.sub(r"\s+", " ", (value or "").strip(" ,"))
    if not value or value.upper() in {"NONE", "UNAVL"}:
        return None
    value = re.sub(r"(?<![A-Za-z0-9])[A-Za-z]{2,}(?![A-Za-z0-9])", lambda m: m.group(0).capitalize(), value)
    return re.sub(r"^P\.?\s*O\.?\s*Box", "PO Box", value, flags=re.I)


def city_case(value: str | None) -> str | None:
    value = re.sub(r"\s+", " ", (value or "").strip(" ,"))
    return _name_case(value) if value else None


def parse_aamva(text: str) -> CdlScanOut:
    f = _parse_fields(text)
    canadian = f.get("DCG", "").upper() == "CAN"

    last = f.get("DCS") or f.get("DAB")
    first = f.get("DAC") or f.get("DCT")
    if first and "," in first:  # older cards: "FIRST,MIDDLE"
        first = first.split(",")[0]
    if not (first and last) and f.get("DAA"):  # oldest cards: "LAST,FIRST,MIDDLE"
        parts = [p for p in re.split(r"[,\s]+", f["DAA"]) if p]
        if len(parts) >= 2:
            last, first = last or parts[0], first or parts[1]

    state = (f.get("DAJ") or "").strip().upper()[:2] or None
    expiry = _parse_date(f.get("DBA"), canadian)
    license_class = (f.get("DCA") or "").strip().upper() or None

    warnings: list[str] = []
    if license_class and license_class[0] not in "ABC":
        warnings.append(f"License class is {license_class}, which is not a commercial (A/B/C) class.")

    street = " ".join(x for x in (f.get("DAG"), f.get("DAH")) if x and x.strip().upper() not in {"NONE", "UNAVL"})

    return CdlScanOut(
        source="barcode",
        first_name=_name_case(first),
        last_name=_name_case(last),
        cdl_number=(f.get("DAQ") or "").strip() or None,
        cdl_state=state,
        cdl_expiry=expiry,
        license_class=license_class,
        address_street=street_case(street),
        address_city=city_case(f.get("DAI")),
        address_state=state,
        address_zip=clean_zip(f.get("DAK")),
        warnings=warnings,
    )


# ---------- AI fallback ----------

class _AiCdl(BaseModel):
    is_drivers_license: bool
    first_name: str | None
    last_name: str | None
    license_number: str | None
    state: str | None
    expiry_date: str | None
    license_class: str | None
    address_street: str | None
    address_city: str | None
    address_state: str | None
    address_zip: str | None


_AI_PROMPT = """This image should show a US or Canadian driver's license (CDL).
Read the printed fields and return them.
- first_name / last_name: the holder's given name and family name, as printed.
- license_number: the license (DL/CDL) number exactly as printed.
- state: the issuing state or province as a 2-letter code.
- expiry_date: the expiration date in YYYY-MM-DD format.
- license_class: the class letter(s), e.g. A, B or C.
- address_street / address_city / address_state (2-letter code) / address_zip: the holder's address.
Use null for any field you cannot read with confidence; do not guess.
If the image is not a driver's license, set is_drivers_license to false."""


def _to_jpeg_b64(img: Image.Image) -> str:
    copy = img.copy()
    copy.thumbnail((1600, 1600))  # plenty for reading text, keeps the request small
    buf = io.BytesIO()
    copy.save(buf, format="JPEG", quality=88)
    return base64.standard_b64encode(buf.getvalue()).decode()


def _read_with_ai(images: list[Image.Image]) -> CdlScanOut | None:
    import anthropic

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
            output_config={"effort": "low"},  # simple extraction; low effort is fast and cheap
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": content}],
            output_format=_AiCdl,
        )
    except anthropic.AuthenticationError:
        log.error("ANTHROPIC_API_KEY was rejected; AI CDL reading is unavailable.")
        return None
    except anthropic.RateLimitError:
        raise CdlReadError("The AI reader is busy right now. Please try again in a minute.")
    except anthropic.APIStatusError as exc:
        log.error("Claude API error %s while reading a CDL", exc.status_code)
        return None
    except anthropic.APIConnectionError:
        log.error("Could not reach the Claude API while reading a CDL")
        return None

    if response.stop_reason == "refusal" or response.parsed_output is None:
        return None
    data = response.parsed_output
    if not data.is_drivers_license:
        raise CdlReadError("This doesn't look like a driver's license.")

    expiry = None
    if data.expiry_date:
        try:
            expiry = date.fromisoformat(data.expiry_date)
        except ValueError:
            expiry = None
    state = (data.state or "").strip().upper()
    address_state = (data.address_state or "").strip().upper()
    return CdlScanOut(
        source="ai",
        first_name=_name_case(data.first_name),
        last_name=_name_case(data.last_name),
        cdl_number=(data.license_number or "").strip() or None,
        cdl_state=state if len(state) == 2 else None,
        cdl_expiry=expiry,
        license_class=(data.license_class or "").strip().upper() or None,
        address_street=street_case(data.address_street),
        address_city=city_case(data.address_city),
        address_state=address_state if len(address_state) == 2 else None,
        address_zip=clean_zip(data.address_zip),
        warnings=["Read by AI from the printed text. Please double-check every field."],
    )


# ---------- Entry point ----------

def _has_any(r: CdlScanOut) -> bool:
    return bool(r.cdl_number or r.last_name or r.first_name or r.cdl_expiry)


def scan_cdl(data: bytes, content_type: str, state: str | None = None) -> CdlScanOut:
    """Read a CDL. `state` is the issuing state the user picked (helps read the front)."""
    images = _load_images(data, content_type)

    def from_barcode(text: str) -> CdlScanOut | None:
        result = parse_aamva(text)
        if not (result.cdl_number or result.last_name):
            return None
        if state and result.cdl_state and result.cdl_state != state:
            result.warnings.append(f"The barcode says this license is from {result.cdl_state}, but you chose {state}.")
        return result

    # 1. Back side: barcode (exact). Quick look first; the full search only if a barcode is there.
    text, seen_damaged = _find_barcode_text(images, thorough=False)
    if not text and seen_damaged:
        text, seen_damaged = _find_barcode_text(images, thorough=True)
    if text and (result := from_barcode(text)):
        return result

    # 2. Front side: local text recognition with the state's rules.
    ocr = None
    try:
        ocr = read_front(images[0], state)
    except Exception:
        log.exception("CDL scan: OCR failed")
    if ocr and ocr.cdl_number and ocr.cdl_expiry:
        return ocr

    # OCR found almost nothing: maybe a back photo too hard for the quick barcode look.
    if not seen_damaged and not (ocr and _has_any(ocr)):
        text, seen_damaged = _find_barcode_text(images, thorough=True)
        if text and (result := from_barcode(text)):
            return result

    # 3. Optional AI, only when a key is configured and OCR came up short.
    if settings.anthropic_api_key:
        result = _read_with_ai(images)
        if result and (result.cdl_number or result.last_name):
            if state and not result.cdl_state:
                result.cdl_state = state
            return result

    if ocr and _has_any(ocr):
        return ocr  # partial, with "Couldn't find …" in its warnings

    if seen_damaged:
        raise CdlReadError(
            "We found the barcode but couldn't read it. Take the photo again: lay the card flat, "
            "avoid glare and shadows, and fill most of the photo with the barcode."
        )
    raise CdlReadError(
        "We couldn't read this license. Use a sharp, well-lit photo of the whole card, "
        "taken straight on without glare. The back (with the barcode) gives the best results."
    )
