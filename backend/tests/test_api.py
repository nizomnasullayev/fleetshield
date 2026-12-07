from datetime import date, timedelta

today = date.today()


def test_auth_rules(client, auth):
    assert client.post("/api/auth/register", json={"company_name": "XY", "full_name": "Xx", "email": "nobody@x.co",
                                                   "password": "short"}).status_code == 422
    client.post("/api/auth/register", json={"company_name": "Dup Co", "full_name": "Du Pe", "email": "Dup@Ex.com", "password": "secret123"})
    dup = client.post("/api/auth/register", json={"company_name": "Dup Co", "full_name": "Du Pe", "email": "dup@ex.com", "password": "secret123"})
    assert dup.status_code == 409
    assert client.post("/api/auth/login", json={"email": "DUP@ex.com", "password": "secret123"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": "dup@ex.com", "password": "wrong"}).status_code == 401
    assert client.get("/api/drivers").status_code == 401


def test_fleet_flow_and_dashboard(client, auth):
    r = client.post("/api/drivers", headers=auth, json={
        "first_name": "Sam", "last_name": "Lee", "phone": "",
        "cdl_expiry": str(today - timedelta(days=3)), "medical_card_expiry": str(today + timedelta(days=10)),
    })
    assert r.status_code == 201, r.text
    driver = r.json()
    r = client.put(f"/api/drivers/{driver['id']}", headers=auth, json={**driver, "phone": "555"})
    assert r.json()["phone"] == "555"

    truck = client.post("/api/trucks", headers=auth, json={"unit_number": "101", "year": "",
                                                           "insurance_expiry": str(today + timedelta(days=90))}).json()
    doc = client.post("/api/documents", headers=auth,
                      data={"doc_type": "permit", "title": "KY permit", "expiry_date": str(today + timedelta(days=5)),
                            "truck_id": str(truck["id"]), "driver_id": ""},
                      files={"file": ("p.pdf", b"%PDF-1.4 test", "application/pdf")})
    assert doc.status_code == 201, doc.text
    doc = doc.json()
    assert client.post("/api/documents", headers=auth, data={"doc_type": "permit"},
                       files={"file": ("x.exe", b"MZ", "application/x-msdownload")}).status_code == 415
    f = client.get(f"/api/documents/{doc['id']}/file", headers=auth)
    assert f.status_code == 200 and f.content == b"%PDF-1.4 test"

    dash = client.get("/api/dashboard", headers=auth).json()
    assert (dash["expired"], dash["due_soon"]) == (1, 2)

    # Deleting a truck keeps its documents, unlinked
    assert client.delete(f"/api/trucks/{truck['id']}", headers=auth).status_code == 204
    assert client.get("/api/documents", headers=auth).json()[0]["truck_id"] is None
    assert client.delete(f"/api/documents/{doc['id']}", headers=auth).status_code == 204
    details = [a["detail"] for a in client.get("/api/activity", headers=auth).json()]
    assert "Added driver Sam Lee" in details and "Deleted KY permit" in details


def test_companies_are_isolated(client, auth):
    driver = client.post("/api/drivers", headers=auth, json={"first_name": "A", "last_name": "B"}).json()
    other = client.post("/api/auth/register", json={"company_name": "Other Co", "full_name": "Ot Her",
                                                     "email": "other-co@example.com", "password": "secret123"}).json()
    h2 = {"Authorization": f"Bearer {other['access_token']}"}
    assert client.get("/api/drivers", headers=h2).json() == []
    assert client.delete(f"/api/drivers/{driver['id']}", headers=h2).status_code == 404
