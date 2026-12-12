"""Read a driver & truck list from an Excel (.xlsx) or CSV file.

Columns are recognised by their headers ("Drivers Full Name", "CDL Expire date", "Unit #",
"NY permit"...), so a carrier can upload the spreadsheet they already keep. Each row may hold a
driver, a truck, or both (the driver who drives that truck). Nothing is saved here: `read_file`
returns rows for the user to check, and `save_rows` writes the ones they keep.
"""

import csv
import io
import re
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .models import Driver, Truck, TruckPermit
from .schemas import ImportDriver, ImportPermit, ImportRow, ImportTruck, PreviewRow

MAX_ROWS = 2000


class ImportFileError(Exception):
    """The file can't be read as a spreadsheet."""


# ---------- Headers ----------

def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def field_for(header: str) -> str | None:
    """Which field a column header means, e.g. "CDL Expire date" -> "driver.cdl_expiry"."""
    h = _norm(header)
    if not h:
        return None
    words = set(h.split())
    has = lambda *parts: any(p in h for p in parts)  # noqa: E731

    # Truck permits. Checked first: "NY permit" must not be read as something else.
    if "ifta" in words:
        return "permit.ifta"
    if has("hut") or words & {"ny", "nys"} and has("permit"):
        return "permit.ny_hut"
    if has("kyu", "kentucky"):
        return "permit.kyu"
    if "nm" in words or has("new mexico"):
        return "permit.nm"
    if has("oregon") or "or" in words and has("permit"):
        return "permit.or"
    if "ct" in words or has("connecticut"):
        return "permit.ct"
    if "carb" in words or has("clean truck"):
        return "permit.carb"
    if has("prepass", "pre pass"):
        return "permit.prepass"

    # Driver
    if has("first name"):
        return "driver.first_name"
    if has("last name", "surname"):
        return "driver.last_name"
    if has("termin"):
        return "driver.termination_date"
    if has("hire"):
        return "driver.hire_date"
    if "dob" in words or has("birth"):
        return "driver.date_of_birth"
    if has("medical", "physical") or "mec" in words:
        return "driver.medical_card_expiry"
    if has("paperwork", "application"):
        return "driver.paperwork_status"
    if has("pre employment", "preemployment", "drug"):
        return "driver.drug_test_status"
    if has("clearing"):
        return "driver.clearinghouse_date" if "date" in words else "driver.clearinghouse_status"
    if "mvr" in words:
        return "driver.mvr_date" if "date" in words else "driver.mvr_status"
    if "cdl" in words or has("license"):
        if has("exp"):
            return "driver.cdl_expiry"
        if "state" in words:
            return "driver.cdl_state"
        return "driver.cdl_number"
    if has("phone", "cell", "mobile"):
        return "driver.phone"
    if has("email", "e mail"):
        return "driver.email"

    # Truck
    if "vin" in words:
        return "truck.vin"
    if "plate" in words:
        return "truck.plate_state" if "state" in words else "truck.plate_number"
    if has("inspection"):
        return "truck.annual_inspection_due"
    if has("cab card", "registration", "irp"):
        return "truck.registration_expiry"
    if has("insurance"):
        return "truck.insurance_expiry"
    if "unit" in words or h in ("truck", "truck number", "truck no"):
        return "truck.unit_number"
    if "make" in words:
        return "truck.make"
    if "model" in words:
        return "truck.model"
    if "year" in words:
        return "truck.year"

    if "name" in words or h in ("driver", "drivers"):
        return "driver.full_name"
    return None


FIELD_LABELS = {
    "driver.full_name": "Driver name",
    "driver.first_name": "First name",
    "driver.last_name": "Last name",
    "driver.phone": "Phone",
    "driver.email": "Email",
    "driver.hire_date": "Hire date",
    "driver.date_of_birth": "Date of birth",
    "driver.termination_date": "Termination date",
    "driver.cdl_number": "CDL number",
    "driver.cdl_state": "CDL state",
    "driver.cdl_expiry": "CDL expires",
    "driver.medical_card_expiry": "Medical card expires",
    "driver.paperwork_status": "Signed paperwork",
    "driver.drug_test_status": "Pre-employment test",
    "driver.clearinghouse_status": "Clearinghouse",
    "driver.clearinghouse_date": "Clearinghouse query date",
    "driver.mvr_status": "MVR",
    "driver.mvr_date": "MVR date",
    "truck.unit_number": "Unit number",
    "truck.vin": "VIN",
    "truck.make": "Make",
    "truck.model": "Model",
    "truck.year": "Year",
    "truck.plate_number": "Plate",
    "truck.plate_state": "Plate state",
    "truck.registration_expiry": "Registration / cab card expires",
    "truck.annual_inspection_due": "Annual inspection due",
    "truck.insurance_expiry": "Insurance expires",
}


def field_label(field: str) -> str:
    if field.startswith("permit."):
        from .schemas import PERMIT_LABELS

        return PERMIT_LABELS[field.split(".", 1)[1]]
    return FIELD_LABELS[field]


# ---------- Values ----------

def _text(value) -> str:
    """A cell as text. Whole numbers stored as floats (phone, CDL number) lose the ".0"."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return " ".join(str(value).split())


# First letters of month names: English, Uzbek (latin) and Russian.
_MONTHS = [
    (1, ("jan", "yan", "янв")), (2, ("feb", "fev", "фев")), (3, ("mar", "мар")),
    (4, ("apr", "апр")), (5, ("may", "май", "мая")), (6, ("jun", "iyun", "июн")),
    (7, ("jul", "iyul", "июл")), (8, ("aug", "avg", "авг")), (9, ("sep", "сен")),
    (10, ("oct", "okt", "окт")), (11, ("nov", "noy", "ноя")), (12, ("dec", "dek", "дек")),
]
_DATE_FORMATS = ("%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d", "%m-%d-%Y", "%m-%d-%y", "%m.%d.%Y", "%Y/%m/%d")
# Words that mean "yes, it's there" in a column that is meant to hold a date (e.g. insurance "Added").
_YES_WORDS = {"added", "have", "yes", "y", "done", "ok", "active", "completed", "signed"}


def _month(word: str) -> int | None:
    word = word.lower()
    for number, prefixes in _MONTHS:
        if word.startswith(prefixes):
            return number
    return None


def parse_date(value) -> tuple[date | None, str | None]:
    """(date, problem). Accepts Excel dates, 07/25/2026, 5/26/2028, 2026-07-25, "#06/08/2027",
    and a month with a year ("2027-Fevral", "Feb 2027": the 1st of that month)."""
    if isinstance(value, datetime):
        return value.date(), None
    if isinstance(value, date):
        return value, None
    if isinstance(value, (int, float)) and 20000 < value < 80000:  # an Excel day number
        return date(1899, 12, 30) + timedelta(days=int(value)), None
    text = _text(value).lstrip("#").strip()
    if not text or text.lower() in _YES_WORDS:
        return None, None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date(), None
        except ValueError:
            pass
    m = re.fullmatch(r"(\d{4})\s*[-/., ]\s*([^\d\s]+)|([^\d\s]+)\s*[-/., ]?\s*(\d{4})", text)
    if m:
        year, word = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
        month = _month(word)
        if month:
            return date(int(year), month, 1), f"“{text}” has no day: used the 1st"
    return None, f"“{text}” is not a date"


_STATUS_WORDS = {
    "waiting": ("waiting", "wait", "pending", "requested", "sent"),
    "na": ("owner", "n/a", "na", "not needed", "not required", "exempt"),
    "done": ("signed", "completed", "complete", "done", "negative", "have", "yes", "passed",
             "received", "ok", "clear", "cleared", "on file"),
    None: ("", "not have", "no", "none", "missing", "not started", "not done", "-"),
}


def parse_status(value) -> tuple[str | None, str | None]:
    """Checklist cell -> (waiting | done | na | None, problem)."""
    text = _text(value).lower()
    if parse_date(value)[0] is not None and not text.isalpha():
        return "done", None  # a date in a status column: it was done that day
    if "positive" in text:
        return None, f"“{_text(value)}”: a positive result. Left as not done"
    for status, words in _STATUS_WORDS.items():
        if text in words or any(text.startswith(w) for w in words if len(w) > 3):
            return status, None
    return None, f"“{_text(value)}” isn't a status we know. Left as not started"


def parse_permit(value) -> tuple[ImportPermit | None, str | None]:
    """Permit cell -> what we know: has it (with a number or expiry date), doesn't have it, or nothing."""
    text = _text(value)
    low = text.lower()
    if not text:
        return None, None
    if low in ("not have", "no", "none", "missing", "n/a", "na", "-", "expired"):
        return ImportPermit(have=False), None
    if low in _YES_WORDS:
        return ImportPermit(have=True), None
    day, problem = parse_date(value)
    if day is not None:
        return ImportPermit(have=True, expiry=day), problem
    return ImportPermit(have=True, number=text[:60]), None  # e.g. a PrePass account number


_MAKES = {
    "frht": "Freightliner", "freightliner": "Freightliner", "fl": "Freightliner",
    "volv": "Volvo", "volvo": "Volvo",
    "kenw": "Kenworth", "kw": "Kenworth", "kenworth": "Kenworth",
    "ptrb": "Peterbilt", "pete": "Peterbilt", "peterbilt": "Peterbilt",
    "intl": "International", "international": "International",
    "mack": "Mack",
    "wsta": "Western Star", "wstr": "Western Star", "western star": "Western Star",
}


def make_name(text: str) -> str | None:
    """"FRHT" -> "Freightliner". None when it isn't a truck make."""
    return _MAKES.get(text.lower())


# ---------- Reading the file ----------

def _sheets(data: bytes, filename: str) -> list[tuple[str, list[list]]]:
    name = filename.lower()
    if name.endswith(".csv"):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        return [("CSV", [row for row in csv.reader(io.StringIO(text), dialect)])]
    if name.endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook

        try:
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception as exc:  # openpyxl raises many kinds of errors for broken files
            raise ImportFileError("This file can't be opened as an Excel workbook.") from exc
        try:
            out = []
            for ws in wb.worksheets:
                if ws.sheet_state != "visible":
                    continue
                rows = []
                for row in ws.iter_rows(values_only=True):
                    rows.append(list(row))
                    if len(rows) > MAX_ROWS + 20:
                        break
                out.append((ws.title, rows))
            return out
        finally:
            wb.close()
    if name.endswith(".xls"):
        raise ImportFileError("Old .xls files aren't supported. Save the file as .xlsx (Excel Workbook) and try again.")
    raise ImportFileError("Upload an Excel (.xlsx) or CSV file.")


def _header_row(rows: list[list]) -> tuple[int, dict[int, str]] | None:
    """The row (within the first 15) that looks most like headers, and its column -> field map."""
    best: tuple[int, dict[int, str]] | None = None
    for i, row in enumerate(rows[:15]):
        fields: dict[int, str] = {}
        for col, cell in enumerate(row):
            field = field_for(_text(cell))
            if field and field not in fields.values():
                fields[col] = field
        names = set(fields.values())
        identifies = names & {"driver.full_name", "driver.first_name", "driver.last_name", "truck.unit_number"}
        if len(fields) >= 2 and identifies and (best is None or len(fields) > len(best[1])):
            best = (i, fields)
    return best


def _sheet_status(sheet: str) -> str:
    s = sheet.lower()
    if "terminat" in s or "fired" in s:
        return "terminated"
    if "inactive" in s:
        return "inactive"
    return "active"


# Endings of surnames common among drivers from Central Asia, Russia, Ukraine, Georgia and Poland
# ("Sultanov", "Aliyeva", "Kovalenko"). Used to guess which word of a full name is the last name.
_SURNAME_ENDINGS = ("ov", "ev", "yev", "ova", "eva", "yeva", "ovich", "evich", "enko", "dze", "shvili", "skiy", "skaya", "sky", "ski")


def looks_like_surname(word: str) -> bool:
    return len(word) > 3 and word.lower().endswith(_SURNAME_ENDINGS)


def _split_name(full: str, order: str) -> tuple[str, str]:
    """(first, last) from a full name. order: "first_last", "last_first", or "auto" to guess
    per name: "Sultanov Gayrat" -> Gayrat Sultanov, "Farhod Nabidjanov" stays as it is."""
    parts = full.split()
    if len(parts) < 2:
        return full, ""
    last_first = order == "last_first"
    if order == "auto":
        last_first = looks_like_surname(parts[0]) and not looks_like_surname(parts[-1])
    if last_first:
        return " ".join(parts[1:]), parts[0]
    return " ".join(parts[:-1]), parts[-1]


def _read_row(cells: dict[str, object], status: str, name_order: str) -> tuple[ImportRow | None, list[str]]:
    issues: list[str] = []
    d: dict = {}
    t: dict = {}
    permits: dict = {}

    def note(field: str, problem: str | None):
        if problem:
            issues.append(f"{field_label(field)}: {problem}")

    for field, raw in cells.items():
        group, name = field.split(".", 1)
        if group == "permit":
            permit, problem = parse_permit(raw)
            note(field, problem)
            if permit is not None:
                permits[name] = permit
        elif name.endswith(("_expiry", "_date", "_due")) or name == "date_of_birth":
            day, problem = parse_date(raw)
            note(field, problem)
            if day is not None:
                (d if group == "driver" else t)[name] = day
        elif name.endswith("_status"):
            if _text(raw):
                value, problem = parse_status(raw)
                note(field, problem)
                d[name] = value
        else:
            text = _text(raw)
            if text:
                (d if group == "driver" else t)[name] = text

    # Names
    full = d.pop("full_name", "")
    if full and not (d.get("first_name") and d.get("last_name")):
        first, last = _split_name(full, name_order)
        d.setdefault("first_name", first)
        d.setdefault("last_name", last)

    driver = None
    if d.get("first_name") or d.get("last_name"):
        if not (d.get("first_name") and d.get("last_name")):
            issues.append(f"Driver “{d.get('first_name') or d.get('last_name')}” needs a first and a last name")
            d.setdefault("first_name", "")
            d.setdefault("last_name", "")
        for key in ("cdl_state",):
            if key in d and not re.fullmatch(r"[A-Za-z]{2}", d[key]):
                note(f"driver.{key}", f"“{d.pop(key)}” is not a 2-letter state")
        if "cdl_state" in d:
            d["cdl_state"] = d["cdl_state"].upper()
        if "email" in d and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", d["email"]):
            note("driver.email", f"“{d.pop('email')}” is not an email address")
        elif "email" in d:
            d["email"] = d["email"].lower()
        d["status"] = status
        driver = ImportDriver.model_construct(**d)

    truck = None
    if "unit_number" in t:
        t["unit_number"] = t["unit_number"].lstrip("#").strip()[:40]
    if status != "terminated" and t.get("unit_number"):  # a terminated driver's old truck: not imported
        if "vin" in t:
            vin = t["vin"].replace(" ", "").upper()
            if len(vin) != 17:
                note("truck.vin", f"“{vin}” is not 17 characters")
                vin = None
            t["vin"] = vin
        if "model" in t and "make" not in t and make_name(t["model"]):
            t["make"] = make_name(t.pop("model"))  # "Model: FRHT" is really the make
        elif "make" in t:
            t["make"] = make_name(t["make"]) or t["make"]
        if "year" in t:
            year = t["year"]
            if year.isdigit() and 1950 <= int(year) <= 2100:
                t["year"] = int(year)
            else:
                note("truck.year", f"“{t.pop('year')}” is not a year")
        if "plate_state" in t:
            if re.fullmatch(r"[A-Za-z]{2}", t["plate_state"]):
                t["plate_state"] = t["plate_state"].upper()
            else:
                note("truck.plate_state", f"“{t.pop('plate_state')}” is not a 2-letter state")
        truck = ImportTruck.model_construct(**{k: v for k, v in t.items() if v is not None})
    elif status == "terminated":
        permits = {}

    if driver is None and truck is None:
        return None, []
    return ImportRow.model_construct(driver=driver, truck=truck, permits=permits if truck else {}), issues


def read_file(db: Session, company_id: int, data: bytes, filename: str, name_order: str = "auto") -> dict:
    """Everything the preview shows: the columns recognised and each row, with what would happen."""
    sheets = []
    rows: list[PreviewRow] = []
    for sheet, cells in _sheets(data, filename):
        found = _header_row(cells)
        if found is None:
            sheets.append({"name": sheet, "used": False, "status": None, "columns": [], "ignored": []})
            continue
        head, columns = found
        header = cells[head]
        status = _sheet_status(sheet)
        sheets.append({
            "name": sheet,
            "used": True,
            "status": status,
            "columns": [{"header": _text(header[c]), "field": f, "label": field_label(f)} for c, f in columns.items()],
            "ignored": [_text(h) for c, h in enumerate(header) if c not in columns and _text(h)],
        })
        for number, row in enumerate(cells[head + 1:], start=head + 2):
            values = {f: (row[c] if c < len(row) else None) for c, f in columns.items()}
            item, issues = _read_row(values, status, name_order)
            if item is None:
                continue
            if len(rows) >= MAX_ROWS:
                raise ImportFileError(f"The file has more than {MAX_ROWS} rows. Split it into smaller files.")
            d = item.driver
            ok = d is None or bool(d.first_name and d.last_name)
            rows.append(PreviewRow(sheet=sheet, row=number, issues=issues, ok=ok, **item.__dict__))

    if not rows:
        raise ImportFileError(
            "No drivers or trucks found. The file needs a header row with columns like "
            "“Driver name” or “First name” / “Last name”, or “Unit #”."
        )

    match = Matcher(db, company_id)
    for r in rows:
        if r.driver is not None:
            r.driver_action = "update" if match.driver(r.driver) else "new"
        if r.truck is not None:
            r.truck_action = "update" if match.truck(r.truck) else "new"
    return {"sheets": sheets, "rows": rows}


# ---------- Saving ----------

def _key(text: str | None) -> str:
    return re.sub(r"[^A-Z0-9]", "", (text or "").upper())


class Matcher:
    """Finds the company's existing driver or truck for an imported row, so importing the same
    file twice updates instead of making copies."""

    def __init__(self, db: Session, company_id: int):
        self.drivers = list(db.scalars(select(Driver).where(Driver.company_id == company_id)))
        self.trucks = list(db.scalars(
            select(Truck).where(Truck.company_id == company_id).options(selectinload(Truck.permits))
        ))

    def driver(self, d: ImportDriver) -> Driver | None:
        if d.cdl_number:
            for x in self.drivers:
                if _key(x.cdl_number) == _key(d.cdl_number):
                    return x
        names = {_key(d.first_name + d.last_name), _key(d.last_name + d.first_name)}
        for x in self.drivers:
            if _key(x.first_name + x.last_name) in names:
                return x
        return None

    def truck(self, t: ImportTruck) -> Truck | None:
        for x in self.trucks:
            if _key(x.unit_number) == _key(t.unit_number):
                return x
        if t.vin:
            for x in self.trucks:
                if _key(x.vin) == _key(t.vin):
                    return x
        return None


def save_rows(db: Session, company_id: int, rows: list[ImportRow]) -> dict:
    """Create or update the drivers and trucks. Only the cells that had something in them change
    an existing record. Returns counts."""
    counts = {"drivers_added": 0, "drivers_updated": 0, "trucks_added": 0, "trucks_updated": 0}
    match = Matcher(db, company_id)
    for row in rows:
        truck = None
        if row.truck is not None:
            values = row.truck.model_dump(exclude_none=True)
            truck = match.truck(row.truck)
            if truck is None:
                truck = Truck(company_id=company_id, status="active", **values)
                db.add(truck)
                match.trucks.append(truck)
                counts["trucks_added"] += 1
            else:
                for key, value in values.items():
                    setattr(truck, key, value)
                counts["trucks_updated"] += 1
            have = {p.kind: p for p in truck.permits}
            for kind, permit in row.permits.items():
                current = have.get(kind)
                if not permit.have:
                    if current is not None:
                        truck.permits.remove(current)
                elif current is None:
                    truck.permits.append(TruckPermit(kind=kind, number=permit.number, expiry=permit.expiry))
                else:
                    current.number = permit.number or current.number
                    current.expiry = permit.expiry or current.expiry
            db.flush()

        if row.driver is not None:
            values = row.driver.model_dump(exclude_none=True)
            driver = match.driver(row.driver)
            if driver is None:
                driver = Driver(company_id=company_id, **values)
                db.add(driver)
                match.drivers.append(driver)
                counts["drivers_added"] += 1
            else:
                for key, value in values.items():
                    setattr(driver, key, value)
                counts["drivers_updated"] += 1
            if driver.status == "terminated":
                driver.truck_id = None
                driver.termination_date = driver.termination_date or date.today()
            elif truck is not None:
                driver.truck_id = truck.id
            db.flush()
    return counts
