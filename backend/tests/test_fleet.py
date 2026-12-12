"""Driver checklist, assigned truck, termination, truck permits, and importing from Excel/CSV."""

import io
from datetime import date, datetime, timedelta

import pytest
from openpyxl import Workbook

from app.fleet_import import field_for, parse_date, parse_permit, parse_status


def _driver(client, auth, **extra):
    res = client.post("/api/drivers", json={"first_name": "Ann", "last_name": "Lee", **extra}, headers=auth)
    assert res.status_code == 201, res.text
    return res.json()


def _truck(client, auth, **extra):
    res = client.post("/api/trucks", json={"unit_number": "101", **extra}, headers=auth)
    assert res.status_code == 201, res.text
    return res.json()


# ---------- Drivers ----------

def test_driver_checklist_and_truck(client, auth):
    truck = _truck(client, auth)
    d = _driver(
        client, auth, truck_id=truck["id"], date_of_birth="1988-03-14",
        paperwork_status="waiting", drug_test_status="done", clearinghouse_status="done",
        clearinghouse_date="2026-02-01", mvr_status="", mvr_date="",
    )
    assert d["truck_id"] == truck["id"]
    assert d["date_of_birth"] == "1988-03-14"
    assert d["paperwork_status"] == "waiting"
    assert d["mvr_status"] is None


def test_driver_bad_checklist_value(client, auth):
    res = client.post("/api/drivers", json={"first_name": "A", "last_name": "B", "mvr_status": "maybe"}, headers=auth)
    assert res.status_code == 422


def test_driver_truck_must_be_own(client, auth):
    other = {"Authorization": auth["Authorization"]}  # same company: allowed
    truck = _truck(client, other)
    assert _driver(client, auth, truck_id=truck["id"])["truck_id"] == truck["id"]
    res = client.post("/api/drivers", json={"first_name": "A", "last_name": "B", "truck_id": 999999}, headers=auth)
    assert res.status_code == 422


def test_terminating_frees_the_truck(client, auth):
    truck = _truck(client, auth)
    d = _driver(client, auth, truck_id=truck["id"])
    res = client.put(f"/api/drivers/{d['id']}", json={**d, "status": "terminated"}, headers=auth)
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["truck_id"] is None
    assert out["termination_date"] == date.today().isoformat()
    # Back to active: no termination date
    out = client.put(f"/api/drivers/{d['id']}", json={**out, "status": "active"}, headers=auth).json()
    assert out["termination_date"] is None


def test_deleting_truck_unassigns_driver(client, auth):
    truck = _truck(client, auth)
    d = _driver(client, auth, truck_id=truck["id"])
    assert client.delete(f"/api/trucks/{truck['id']}", headers=auth).status_code == 204
    drivers = client.get("/api/drivers", headers=auth).json()
    assert next(x for x in drivers if x["id"] == d["id"])["truck_id"] is None


# ---------- Trucks ----------

def test_truck_permits(client, auth):
    t = _truck(client, auth, permits=[
        {"kind": "ny_hut", "number": "123", "expiry": "2027-12-31"},
        {"kind": "prepass", "number": "777000111"},
    ])
    assert [p["kind"] for p in t["permits"]] == ["ny_hut", "prepass"]
    # Replace: drop PrePass, add IFTA, change NY HUT
    body = {**t, "permits": [{"kind": "ny_hut", "expiry": "2028-12-31"}, {"kind": "ifta", "expiry": "2026-12-31"}]}
    t2 = client.put(f"/api/trucks/{t['id']}", json=body, headers=auth).json()
    assert {p["kind"]: p["expiry"] for p in t2["permits"]} == {"ifta": "2026-12-31", "ny_hut": "2028-12-31"}
    listed = next(x for x in client.get("/api/trucks", headers=auth).json() if x["id"] == t["id"])
    assert len(listed["permits"]) == 2


def test_truck_permit_twice_is_rejected(client, auth):
    res = client.post("/api/trucks", json={"unit_number": "9", "permits": [{"kind": "kyu"}, {"kind": "kyu"}]}, headers=auth)
    assert res.status_code == 422
    res = client.post("/api/trucks", json={"unit_number": "9", "permits": [{"kind": "moon"}]}, headers=auth)
    assert res.status_code == 422


def test_dashboard_alerts_for_permits_and_yearly_checks(client, auth):
    soon = date.today() + timedelta(days=10)
    _truck(client, auth, permits=[{"kind": "kyu", "expiry": soon.isoformat()}])
    a_year_ago = date.today() - timedelta(days=360)  # due again in ~5 days
    _driver(client, auth, mvr_status="done", mvr_date=a_year_ago.isoformat(), clearinghouse_date="2020-01-01")
    items = {(a["name"], a["item"], a["status"]) for a in client.get("/api/dashboard", headers=auth).json()["alerts"]}
    assert ("Truck #101", "KYU", "due_soon") in items
    assert ("Ann Lee", "Annual MVR", "due_soon") in items
    assert ("Ann Lee", "Clearinghouse query", "expired") in items


# ---------- Import: reading values ----------

@pytest.mark.parametrize("header,field", [
    ("Drivers Full Name", "driver.full_name"),
    ("Hired date", "driver.hire_date"),
    ("Medical Examiner's Certificate expr.date", "driver.medical_card_expiry"),
    ("CDL Expire date", "driver.cdl_expiry"),
    ("CDL", "driver.cdl_number"),
    ("DOB", "driver.date_of_birth"),
    ("Signed paperwork", "driver.paperwork_status"),
    ("Pre-employment Test Result", "driver.drug_test_status"),
    ("Clearing House", "driver.clearinghouse_status"),
    ("MVR", "driver.mvr_status"),
    ("Annual Inspection expire date", "truck.annual_inspection_due"),
    ("Cab card expire date", "truck.registration_expiry"),
    ("Unit #", "truck.unit_number"),
    ("Plate #", "truck.plate_number"),
    ("VIN #", "truck.vin"),
    ("NM permit", "permit.nm"),
    ("NY permit", "permit.ny_hut"),
    ("KYU permit", "permit.kyu"),
    ("CARB", "permit.carb"),
    ("IFTA Decals", "permit.ifta"),
    ("Prepass", "permit.prepass"),
    ("insurance", "truck.insurance_expiry"),
    ("Order", None),
    ("Phone", "driver.phone"),
    ("Email", "driver.email"),
])
def test_headers(header, field):
    assert field_for(header) == field


@pytest.mark.parametrize("value,expected", [
    ("07/25/2026", date(2026, 7, 25)),
    ("5/26/2028", date(2028, 5, 26)),
    ("#06/08/2027", date(2027, 6, 8)),
    ("2026-12-03", date(2026, 12, 3)),
    (datetime(2027, 1, 31, 0, 0), date(2027, 1, 31)),
    (46387, date(2026, 12, 31)),  # Excel day number
    ("2027-Fevral", date(2027, 2, 1)),
    ("Added", None),
    ("", None),
])
def test_dates(value, expected):
    assert parse_date(value)[0] == expected


def test_bad_date_is_reported():
    assert parse_date("soon")[1]


@pytest.mark.parametrize("value,expected", [
    ("Signed", "done"), ("Negative", "done"), ("Completed", "done"), ("Have", "done"),
    ("Waiting for driver", "waiting"), ("Owner", "na"), ("Not Have", None), ("Positive", None),
])
def test_statuses(value, expected):
    assert parse_status(value)[0] == expected


def test_permit_values():
    assert parse_permit("Have")[0].have is True
    assert parse_permit("Not Have")[0].have is False
    assert parse_permit("")[0] is None
    p = parse_permit(777517916)[0]
    assert p.have and p.number == "777517916"
    p = parse_permit("12/31/2026")[0]
    assert p.have and p.expiry == date(2026, 12, 31)


@pytest.mark.parametrize("full,order,expected", [
    ("Sultanov Gayrat", "auto", ("Gayrat", "Sultanov")),
    ("Farhod Nabidjanov", "auto", ("Farhod", "Nabidjanov")),
    ("Zeyad AL Ziyadi", "auto", ("Zeyad AL", "Ziyadi")),
    ("Aliyeva Dilnoza", "auto", ("Dilnoza", "Aliyeva")),
    ("John Smith", "auto", ("John", "Smith")),
    ("Smith John", "last_first", ("John", "Smith")),
    ("Nazarov Zanshitjon", "first_last", ("Nazarov", "Zanshitjon")),
])
def test_name_order(full, order, expected):
    from app.fleet_import import _split_name

    assert _split_name(full, order) == expected


# ---------- Import: whole file ----------

HEADERS = [
    "Order", "Drivers Full Name", "Hired date", "Phone", "Email", "Medical Examiner's Certificate expr.date",
    "CDL Expire date", "CDL", "DOB", "Signed paperwork", "Pre-employment Test Result", "Clearing House", "MVR",
    "Annual Inspection expire date", "Cab card expire date", "Unit #", "Plate #", "Model", "VIN #",
    "NM permit", "NY permit", "KYU permit", "CARB", "IFTA Decals", "Prepass", "insurance",
]


def _workbook() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Active"
    ws.append(HEADERS)
    ws.append([1, "Testov Bobur", "07/25/2026", 2155550100, "bobur@example.com", "12/03/2026", "03/15/2028",
               31330000, "03/14/1988", "Owner", "Negative", "Completed", "Have", "2027-Fevral", "01/31/2027",
               707, "AH55000", "FRHT", "3AKJHHDR8MSMN4759", "Not Have", "Have", "Have", "Not Have", None,
               777000001, "Added"])
    ws.append([2, "Rustam Samadov", datetime(2026, 8, 24), "415 555 0101", "rustam@example.com", "5/26/2028",
               "01/17/2030", 32360000, "#01/16/1992", "Waiting for driver", "Negative", "Completed", "Have",
               "#06/08/2027", "05/31/2027", 12, "AH92000", "VOLVO", "4V4NC9EH4KN872546", "Not Have", "Have", "Have",
               "Not Have", None, None, "Added"])
    ws.append([3, "Madonna", None, None, None, None, None, None, None, None, None, None, None, None, None,
               None, None, None, None, None, None, None, None, None, None, None])
    ws.append([])  # empty rows are skipped
    term = wb.create_sheet("Terminated")
    term.append(HEADERS)
    term.append([1, "Karimov Odil", "01/10/2025", None, None, None, None, 30000000, None, None, None, None, None,
                 None, None, 707, None, None, None, None, None, None, None, None, None, None])
    notes = wb.create_sheet("Notes")
    notes.append(["Website", "Login"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _preview(client, auth, data: bytes, name="list.xlsx", order="auto"):
    return client.post(
        "/api/import/preview", files={"file": (name, data, "application/octet-stream")},
        data={"name_order": order}, headers=auth,
    )


def test_import_preview(client, auth):
    res = _preview(client, auth, _workbook())
    assert res.status_code == 200, res.text
    out = res.json()
    sheets = {s["name"]: s for s in out["sheets"]}
    assert sheets["Active"]["used"] and sheets["Terminated"]["status"] == "terminated"
    assert not sheets["Notes"]["used"]
    assert "Order" in sheets["Active"]["ignored"]

    rows = out["rows"]
    assert len(rows) == 4  # 3 on Active (one has a single name), 1 on Terminated
    first = rows[0]
    assert first["driver"]["first_name"] == "Bobur" and first["driver"]["last_name"] == "Testov"
    assert first["driver"]["phone"] == "2155550100"
    assert first["driver"]["cdl_number"] == "31330000"
    assert first["driver"]["paperwork_status"] == "na"
    assert first["driver"]["drug_test_status"] == "done"
    assert first["truck"]["unit_number"] == "707"
    assert first["truck"]["make"] == "Freightliner" and first["truck"]["model"] is None
    assert first["truck"]["annual_inspection_due"] == "2027-02-01"
    assert first["permits"]["nm"]["have"] is False
    assert first["permits"]["prepass"]["number"] == "777000001"
    assert "ifta" not in first["permits"]
    assert any("no day" in i for i in first["issues"])
    assert first["driver_action"] == "new" and first["truck_action"] == "new"

    assert (rows[1]["driver"]["first_name"], rows[1]["driver"]["last_name"]) == ("Rustam", "Samadov")
    assert rows[1]["driver"]["paperwork_status"] == "waiting"
    assert rows[1]["driver"]["date_of_birth"] == "1992-01-16"
    assert rows[2]["ok"] is False  # "Madonna": one name
    term = rows[3]
    assert term["driver"]["status"] == "terminated" and term["truck"] is None


def test_import_saves_and_reimport_updates(client, auth):
    rows = [r for r in _preview(client, auth, _workbook()).json()["rows"] if r["ok"]]
    res = client.post("/api/import", json={"rows": rows}, headers=auth)
    assert res.status_code == 200, res.text
    assert res.json() == {"drivers_added": 3, "drivers_updated": 0, "trucks_added": 2, "trucks_updated": 0}

    drivers = {d["last_name"]: d for d in client.get("/api/drivers", headers=auth).json()}
    trucks = {t["unit_number"]: t for t in client.get("/api/trucks", headers=auth).json()}
    assert drivers["Testov"]["truck_id"] == trucks["707"]["id"]
    assert drivers["Karimov"]["status"] == "terminated" and drivers["Karimov"]["truck_id"] is None
    assert {p["kind"] for p in trucks["707"]["permits"]} == {"ny_hut", "kyu", "prepass"}

    # The same file again: everything is matched, nothing is doubled
    again = _preview(client, auth, _workbook()).json()["rows"]
    assert {r["driver_action"] for r in again if r["ok"]} == {"update"}
    res = client.post("/api/import", json={"rows": [r for r in again if r["ok"]]}, headers=auth)
    assert res.json() == {"drivers_added": 0, "drivers_updated": 3, "trucks_added": 0, "trucks_updated": 2}
    assert len(client.get("/api/drivers", headers=auth).json()) == 3


def test_import_csv(client, auth):
    csv_text = "First Name,Last Name,CDL Exp,Unit\nJohn,Smith,12/31/2027,55\n"
    out = _preview(client, auth, csv_text.encode(), name="drivers.csv").json()
    row = out["rows"][0]
    assert row["driver"]["first_name"] == "John" and row["driver"]["cdl_expiry"] == "2027-12-31"
    assert row["truck"]["unit_number"] == "55"


def test_import_bad_files(client, auth):
    assert _preview(client, auth, b"junk", name="x.xlsx").status_code == 422
    assert _preview(client, auth, b"junk", name="x.xls").status_code == 422
    assert _preview(client, auth, b"a,b\n1,2\n", name="x.csv").status_code == 422  # no known columns
    assert _preview(client, auth, b"x", name="x.pdf").status_code == 422


def test_viewer_cannot_import(client, auth):
    from app.database import SessionLocal
    from app.models import User

    me = client.get("/api/auth/me", headers=auth).json()["user"]
    with SessionLocal() as db:
        user = db.get(User, me["id"])
        user.role = "viewer"
        db.commit()
    assert _preview(client, auth, _workbook()).status_code == 403  # roles are read on every request
    assert client.post("/api/import", json={"rows": [{"truck": {"unit_number": "1"}}]}, headers=auth).status_code == 403
