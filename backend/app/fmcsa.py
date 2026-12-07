"""Carrier safety data from FMCSA's public datasets (data.transportation.gov, no key needed).

Four datasets are used, all filtered by USDOT number:
  * Company Census (az4n-8mr2)      - name, address, status, power units, drivers, MCS-150 date, rating
  * Authority + insurance (inys-ebih) - MC docket, operating authority status, BIPD insurance on file
  * SMS inspections (rbkj-cgst)     - every roadside inspection in the last 24 months
  * SMS violations (8mt8-2mdr)      - the violations cited on those inspections

The SMS files are a rolling 24-month window that FMCSA refreshes about once a month, so the
numbers here can lag a few weeks behind the FMCSA website.
"""

from __future__ import annotations

import html
import logging
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone

import httpx

from .config import settings

log = logging.getLogger("fleetshield")

BASE_URL = "https://data.transportation.gov/resource"
CENSUS = "az4n-8mr2"
AUTHORITY = "inys-ebih"
INSPECTIONS = "rbkj-cgst"
VIOLATIONS = "8mt8-2mdr"

PAGE_SIZE = 5000
MAX_ROWS = 50_000  # the biggest fleets have tens of thousands of inspections; stop there
RECENT_LIMIT = 100  # inspections kept (with their violations) for the table
RETRIES = 3

# Only the columns we use (the full rows are ~40 columns).
INSPECTION_COLUMNS = (
    "unique_id,report_number,insp_date,report_state,insp_level_id,driver_oos_total,"
    "vehicle_oos_total,hazmat_oos_total,unit_type_desc,unit_make,unit_license,vin"
)
VIOLATION_COLUMNS = "unique_id,viol_code,basic_desc,oos_indicator,section_desc,viol_unit"

STATUS = {"A": "Active", "I": "Inactive", "P": "Pending"}
OPERATION = {"A": "Interstate", "B": "Intrastate (hazmat)", "C": "Intrastate (non-hazmat)"}
RATING = {"S": "Satisfactory", "C": "Conditional", "U": "Unsatisfactory"}
LEVELS = {
    "1": "Level I - Full",
    "2": "Level II - Walk-around",
    "3": "Level III - Driver only",
    "4": "Level IV - Special",
    "5": "Level V - Vehicle only",
    "6": "Level VI - Radioactive",
    "7": "Level VII - Jurisdictional",
    "8": "Level VIII - Electronic",
}
# FMCSA counts the driver OOS rate over inspections that check the driver, and the vehicle
# OOS rate over inspections that check the vehicle.
DRIVER_LEVELS = {"1", "2", "3", "6"}
VEHICLE_LEVELS = {"1", "2", "5", "6"}


class FmcsaError(Exception):
    """FMCSA could not be reached or answered with an error."""


class CarrierNotFound(Exception):
    """No carrier with that USDOT number."""


# ---------- fetching ----------

def _client() -> httpx.Client:
    headers = {"Accept": "application/json"}
    if settings.socrata_app_token:
        headers["X-App-Token"] = settings.socrata_app_token
    return httpx.Client(base_url=BASE_URL, headers=headers, timeout=30)


def _get(client: httpx.Client, dataset: str, params: dict) -> list[dict]:
    for attempt in range(RETRIES + 1):
        try:
            r = client.get(f"/{dataset}.json", params=params)
        except httpx.HTTPError as e:
            if attempt < RETRIES:
                time.sleep(1 + attempt)
                continue
            raise FmcsaError(f"Couldn't reach FMCSA ({type(e).__name__})") from e
        if r.status_code == 200:
            return r.json()
        # 429 = too many requests (common without an app token), 5xx = their server is busy
        if (r.status_code == 429 or r.status_code >= 500) and attempt < RETRIES:
            wait = r.headers.get("Retry-After", "")
            time.sleep(min(int(wait), 10) if wait.isdigit() else 2 * (attempt + 1))
            continue
        if r.status_code == 429:
            raise FmcsaError("FMCSA's data portal is limiting requests right now")
        raise FmcsaError(f"FMCSA answered with HTTP {r.status_code}")
    raise FmcsaError("Couldn't reach FMCSA")


def _get_all(client: httpx.Client, dataset: str, params: dict) -> list[dict]:
    """Read every row, a page at a time."""
    rows: list[dict] = []
    while len(rows) < MAX_ROWS:
        page = _get(client, dataset, {**params, "$limit": PAGE_SIZE, "$offset": len(rows), "$order": ":id"})
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            break
    return rows


def fetch_raw(dot: str) -> dict[str, list[dict]]:
    """Download the four datasets for one carrier in parallel."""
    with _client() as client, ThreadPoolExecutor(max_workers=4) as pool:
        jobs = {
            "census": pool.submit(_get, client, CENSUS, {"dot_number": dot}),
            "authority": pool.submit(_get, client, AUTHORITY, {"usdot_number": dot}),
            "inspections": pool.submit(
                _get_all, client, INSPECTIONS, {"dot_number": dot, "$select": INSPECTION_COLUMNS}
            ),
            "violations": pool.submit(
                _get_all, client, VIOLATIONS, {"dot_number": dot, "$select": VIOLATION_COLUMNS}
            ),
        }
        return {name: job.result() for name, job in jobs.items()}


# ---------- cleaning helpers ----------

def _text(v) -> str | None:
    if v is None:
        return None
    # basic_desc comes as e.g. "Controlled Substances/&#8203;Alcohol"
    v = html.unescape(str(v)).replace("​", "").strip()
    return v or None


def _int(v) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


def _ymd(v) -> date | None:
    """Census dates look like 20260417."""
    try:
        return datetime.strptime(str(v)[:8], "%Y%m%d").date()
    except (TypeError, ValueError):
        return None


def _dmy(v) -> date | None:
    """SMS dates look like 30-OCT-24."""
    try:
        return datetime.strptime(str(v).strip().title(), "%d-%b-%y").date()
    except (TypeError, ValueError):
        return None


def _yes(v) -> bool:
    return str(v).strip().upper() in {"Y", "YES", "TRUE", "1"}


def _unit(code) -> str | None:
    code = str(code or "").upper()
    if code == "D":
        return "Driver"
    if code == "1":
        return "Power unit"
    if code.isdigit():
        return "Trailer"
    return None


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def _rate(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


# ---------- building the report ----------

def _carrier(row: dict, today: date) -> dict:
    mcs150 = _ymd(row.get("mcs150_date"))
    dockets = []
    for i in (1, 2, 3):
        number = _text(row.get(f"docket{i}"))
        if number:
            dockets.append(f"{_text(row.get(f'docket{i}prefix')) or ''}{number}")
    return {
        "legal_name": _text(row.get("legal_name")),
        "dba_name": _text(row.get("dba_name")),
        "status": STATUS.get(row.get("status_code"), _text(row.get("status_code")) or "Unknown"),
        "operation": OPERATION.get(row.get("carrier_operation")),
        "classification": (_text(row.get("classdef")) or "").title() or None,
        "street": _text(row.get("phy_street")),
        "city": _text(row.get("phy_city")),
        "state": _text(row.get("phy_state")),
        "zip": _text(row.get("phy_zip")),
        "phone": _text(row.get("phone")),
        "power_units": _int(row.get("power_units")),
        "drivers": _int(row.get("total_drivers")),
        "hazmat": _yes(row.get("hm_ind")),
        "dockets": dockets,
        "mcs150_date": _iso(mcs150),
        "mcs150_mileage": _int(row.get("mcs150_mileage")) or None,
        "mcs150_mileage_year": _text(row.get("mcs150_mileage_year")),
        # The MCS-150 must be updated every 24 months.
        "mcs150_overdue": mcs150 is None or (today - mcs150).days > 730,
        "safety_rating": RATING.get(row.get("safety_rating")),
        "safety_rating_date": _iso(_ymd(row.get("safety_rating_date"))),
        "added": _iso(_ymd(row.get("add_date"))),
    }


def _authority(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        out.append({
            "docket": _text(r.get("docket_number")),
            "type": _text(r.get("op_auth_type")),
            "status": _text(r.get("op_auth_status")) or "Unknown",
            "bipd_on_file": _int(r.get("bipd_file")),
            "bipd_required": _int(r.get("min_cov_amount")),
            "cargo_on_file": _yes(r.get("cargo_file")),
            "bond_on_file": _yes(r.get("bond_file")),
        })
    # Active first, then by docket
    out.sort(key=lambda a: (a["status"] != "Active", a["docket"] or ""))
    return out


def build_report(dot: str, raw: dict[str, list[dict]], today: date | None = None) -> dict:
    today = today or date.today()
    if not raw["census"]:
        raise CarrierNotFound(dot)

    viol_by_insp: dict[str, list[dict]] = defaultdict(list)
    basics: dict[str, dict] = {}
    top: Counter = Counter()
    top_info: dict[str, dict] = {}
    for v in raw["violations"]:
        basic = _text(v.get("basic_desc")) or "Other"
        oos = _yes(v.get("oos_indicator"))
        code = _text(v.get("viol_code")) or "?"
        desc = _text(v.get("section_desc")) or ""
        item = {"code": code, "description": desc, "basic": basic, "oos": oos, "unit": _unit(v.get("viol_unit"))}
        viol_by_insp[str(v.get("unique_id"))].append(item)

        b = basics.setdefault(basic, {"name": basic, "violations": 0, "oos": 0})
        b["violations"] += 1
        b["oos"] += oos
        top[code] += 1
        info = top_info.setdefault(code, {"code": code, "description": desc, "basic": basic, "oos": 0})
        info["oos"] += oos

    inspections = []
    for r in raw["inspections"]:
        insp_date = _dmy(r.get("insp_date"))
        level = str(r.get("insp_level_id") or "")
        make = _text(r.get("unit_make"))
        unit = " · ".join(x for x in [(_text(r.get("unit_type_desc")) or "").title(), make and make.title()] if x)
        inspections.append({
            "id": str(r.get("unique_id")),
            "report_number": _text(r.get("report_number")),
            "date": insp_date,
            "state": _text(r.get("report_state")),
            "level": level,
            "level_name": LEVELS.get(level, f"Level {level}" if level else "Unknown"),
            "unit": unit or None,
            "vin": _text(r.get("vin")),
            "plate": _text(r.get("unit_license")),
            "driver_oos": _int(r.get("driver_oos_total")) > 0,
            "vehicle_oos": _int(r.get("vehicle_oos_total")) > 0,
            "hazmat_oos": _int(r.get("hazmat_oos_total")) > 0,
        })
    inspections.sort(key=lambda i: (i["date"] or date.min, i["id"]), reverse=True)

    driver_checked = [i for i in inspections if i["level"] in DRIVER_LEVELS]
    vehicle_checked = [i for i in inspections if i["level"] in VEHICLE_LEVELS]
    driver_oos = sum(i["driver_oos"] for i in driver_checked)
    vehicle_oos = sum(i["vehicle_oos"] for i in vehicle_checked)
    dates = [i["date"] for i in inspections if i["date"]]

    recent = []
    for i in inspections[:RECENT_LIMIT]:
        violations = viol_by_insp.get(i["id"], [])
        recent.append({**i, "date": _iso(i["date"]), "violations": violations})

    return {
        "dot_number": dot,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "carrier": _carrier(raw["census"][0], today),
        "authority": _authority(raw["authority"]),
        "inspections": {
            "total": len(inspections),
            "with_violations": sum(1 for i in inspections if viol_by_insp.get(i["id"])),
            "driver_checked": len(driver_checked),
            "driver_oos": driver_oos,
            "driver_oos_rate": _rate(driver_oos, len(driver_checked)),
            "vehicle_checked": len(vehicle_checked),
            "vehicle_oos": vehicle_oos,
            "vehicle_oos_rate": _rate(vehicle_oos, len(vehicle_checked)),
            "first_date": _iso(min(dates)) if dates else None,
            "last_date": _iso(max(dates)) if dates else None,
        },
        "violations_total": len(raw["violations"]),
        "basics": sorted(basics.values(), key=lambda b: (-b["violations"], b["name"])),
        "top_violations": [{**top_info[code], "count": n} for code, n in top.most_common(10)],
        "recent": recent,
        "recent_limit": RECENT_LIMIT,
    }


def lookup(dot: str) -> dict:
    raw = fetch_raw(dot)
    report = build_report(dot, raw)
    log.info(
        "FMCSA lookup DOT %s: %d inspections, %d violations",
        dot, report["inspections"]["total"], report["violations_total"],
    )
    return report
