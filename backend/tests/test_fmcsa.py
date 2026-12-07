"""FMCSA lookup: report building from sample rows, caching, errors, truck matching. No network."""

from datetime import date

import pytest

from app import fmcsa

DOT = "1234567"


def sample_raw() -> dict:
    """Fake rows shaped like the real data.transportation.gov answers."""
    return {
        "census": [{
            "dot_number": DOT, "legal_name": "SAMPLE HAULING LLC", "status_code": "A", "carrier_operation": "A",
            "classdef": "AUTHORIZED FOR HIRE", "phy_city": "SPRINGFIELD", "phy_state": "IL", "power_units": "5",
            "total_drivers": "6", "mcs150_date": "20230105", "docket1prefix": "MC", "docket1": "999001",
            "hm_ind": "N", "safety_rating": "S", "safety_rating_date": "20190301", "add_date": "20180101",
        }],
        "authority": [
            {"docket_number": "MC999001", "op_auth_type": "Motor Carrier of Property", "op_auth_status": "Active",
             "bipd_file": "750000.000000", "min_cov_amount": "750000.000000", "cargo_file": "N", "bond_file": "N"},
        ],
        "inspections": [
            # level 1 = driver + vehicle, vehicle out of service
            {"unique_id": "1", "report_number": "R1", "insp_date": "05-MAR-26", "report_state": "TX", "insp_level_id": "1",
             "driver_oos_total": "0", "vehicle_oos_total": "1", "unit_type_desc": "TRUCK TRACTOR",
             "unit_make": "FREIGHTLINER", "vin": "1FUJGLDR0CLBP8834"},
            # level 3 = driver only, driver out of service
            {"unique_id": "2", "report_number": "R2", "insp_date": "20-JAN-26", "report_state": "OK", "insp_level_id": "3",
             "driver_oos_total": "1", "vehicle_oos_total": "0", "vin": "OTHERVIN000000000"},
            # level 2, clean
            {"unique_id": "3", "report_number": "R3", "insp_date": "11-NOV-25", "report_state": "TX", "insp_level_id": "2",
             "driver_oos_total": "0", "vehicle_oos_total": "0"},
        ],
        "violations": [
            {"unique_id": "1", "viol_code": "393.47E", "basic_desc": "Vehicle Maintenance", "oos_indicator": "true",
             "section_desc": "Clamp or roto-chamber type brake out of adjustment", "viol_unit": "1"},
            {"unique_id": "1", "viol_code": "393.9", "basic_desc": "Vehicle Maintenance", "oos_indicator": "false",
             "section_desc": "Inoperable lamp", "viol_unit": "2"},
            {"unique_id": "2", "viol_code": "395.8A", "basic_desc": "Hours-of-Service Compliance", "oos_indicator": "true",
             "section_desc": "No record of duty status", "viol_unit": "D"},
            {"unique_id": "2", "viol_code": "392.4", "basic_desc": "Controlled Substances/&#8203;Alcohol",
             "oos_indicator": "true", "section_desc": "Driver uses or is in possession of drugs", "viol_unit": "D"},
        ],
    }


def test_build_report():
    r = fmcsa.build_report(DOT, sample_raw(), today=date(2026, 6, 1))
    c = r["carrier"]
    assert c["legal_name"] == "SAMPLE HAULING LLC"
    assert c["status"] == "Active" and c["operation"] == "Interstate"
    assert c["classification"] == "Authorized For Hire"
    assert c["dockets"] == ["MC999001"]
    assert c["mcs150_date"] == "2023-01-05" and c["mcs150_overdue"] is True  # older than 24 months
    assert c["safety_rating"] == "Satisfactory"
    assert r["authority"][0]["bipd_on_file"] == 750000

    i = r["inspections"]
    assert i["total"] == 3 and i["with_violations"] == 2
    assert (i["driver_checked"], i["driver_oos"], i["driver_oos_rate"]) == (3, 1, 33.3)
    assert (i["vehicle_checked"], i["vehicle_oos"], i["vehicle_oos_rate"]) == (2, 1, 50.0)
    assert (i["first_date"], i["last_date"]) == ("2025-11-11", "2026-03-05")

    basics = {b["name"]: b for b in r["basics"]}
    assert basics["Vehicle Maintenance"] == {"name": "Vehicle Maintenance", "violations": 2, "oos": 1}
    assert "Controlled Substances/Alcohol" in basics  # HTML entity and zero-width space removed

    assert [x["id"] for x in r["recent"]] == ["1", "2", "3"]  # newest first
    first = r["recent"][0]
    assert first["level_name"].startswith("Level I ") and first["vehicle_oos"] and first["unit"] == "Truck Tractor · Freightliner"
    assert [(v["code"], v["unit"], v["oos"]) for v in first["violations"]] == [
        ("393.47E", "Power unit", True), ("393.9", "Trailer", False)
    ]


def test_mcs150_recent_is_not_overdue():
    raw = sample_raw()
    raw["census"][0]["mcs150_date"] = "20260101"
    assert fmcsa.build_report(DOT, raw, today=date(2026, 6, 1))["carrier"]["mcs150_overdue"] is False


def test_carrier_with_no_inspections():
    raw = sample_raw()
    raw["inspections"], raw["violations"] = [], []
    r = fmcsa.build_report(DOT, raw)
    assert r["inspections"]["total"] == 0 and r["inspections"]["driver_oos_rate"] is None
    assert r["basics"] == [] and r["recent"] == []


@pytest.fixture
def fake_fmcsa(monkeypatch):
    calls = []

    def fake_fetch(dot):
        calls.append(dot)
        if dot == "7":
            raise fmcsa.FmcsaError("Couldn't reach FMCSA (ConnectTimeout)")
        raw = sample_raw()
        if dot != DOT:
            raw["census"] = []
        return raw

    monkeypatch.setattr(fmcsa, "fetch_raw", fake_fetch)
    return calls


def test_lookup_endpoint_caches(client, auth, fake_fmcsa):
    res = client.get(f"/api/fmcsa/carrier/{DOT}", headers=auth)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["carrier"]["legal_name"] == "SAMPLE HAULING LLC" and body["is_mine"] is False
    assert body["warning"] is None

    # second time comes from the cache; a refresh right away does too (5 minute minimum)
    assert client.get(f"/api/fmcsa/carrier/{DOT}", headers=auth).status_code == 200
    assert client.get(f"/api/fmcsa/carrier/{DOT}?refresh=true", headers=auth).status_code == 200
    assert fake_fmcsa == [DOT]


def test_lookup_errors(client, auth, fake_fmcsa):
    assert client.get("/api/fmcsa/carrier/abc", headers=auth).status_code == 422
    assert client.get("/api/fmcsa/carrier/123456789", headers=auth).status_code == 422
    res = client.get("/api/fmcsa/carrier/555", headers=auth)
    assert res.status_code == 404 and "555" in res.json()["detail"]
    res = client.get("/api/fmcsa/carrier/7", headers=auth)
    assert res.status_code == 502 and "try again" in res.json()["detail"]
    assert client.get(f"/api/fmcsa/carrier/{DOT}").status_code in (401, 403)  # needs login


def test_company_dot_and_truck_matching(client, auth, fake_fmcsa):
    res = client.put("/api/company", headers=auth, json={"name": "Sample Hauling", "dot_number": "12345678x"})
    assert res.status_code == 422
    res = client.put("/api/company", headers=auth, json={"name": "Sample Hauling", "dot_number": DOT, "mc_number": "MC999001"})
    assert res.status_code == 200 and res.json()["dot_number"] == DOT
    assert client.get("/api/auth/me", headers=auth).json()["company"]["dot_number"] == DOT

    truck = {"unit_number": "12", "vin": "1fujgldr0clbp8834"}  # lowercase on purpose
    assert client.post("/api/trucks", headers=auth, json=truck).status_code == 201

    body = client.get(f"/api/fmcsa/carrier/{DOT}", headers=auth).json()
    assert body["is_mine"] is True
    assert body["truck_matches"] == {"1": "Truck #12"}

    activity = client.get("/api/activity", headers=auth).json()
    assert any("dot number" in a["detail"] for a in activity)
