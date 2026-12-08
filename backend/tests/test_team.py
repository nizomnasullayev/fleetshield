"""Team members: invites, roles and what each role may do. No real email is sent."""

from datetime import datetime, timedelta, timezone

import pytest

from app.config import settings
from app.database import SessionLocal
from app.models import Invite
from app.routers import team


def _invite(client, auth, email, role="editor"):
    res = client.post("/api/team/invites", headers=auth, json={"email": email, "role": role})
    assert res.status_code == 201, res.text
    return res.json()


def _join(client, link, name="New Person"):
    token = link.rsplit("/", 1)[1]
    res = client.post("/api/auth/accept-invite", json={"token": token, "full_name": name, "password": "secret123"})
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}, res.json()


def _member_id(client, auth, email):
    return next(m["id"] for m in client.get("/api/team", headers=auth).json()["members"] if m["email"] == email)


def test_invite_by_link_and_join(client, auth):
    created = _invite(client, auth, "Dispatch@Example.com", "editor")
    assert created["emailed"] is False and created["invite"]["email"] == "dispatch@example.com"
    assert created["link"].startswith(settings.app_url.rstrip("/") + "/invite/")
    token = created["link"].rsplit("/", 1)[1]

    info = client.get(f"/api/auth/invite/{token}").json()
    assert info["email"] == "dispatch@example.com" and info["role"] == "editor"
    assert info["invited_by_name"] == "Test Owner" and info["company_name"].startswith("Company")

    assert len(client.get("/api/team", headers=auth).json()["invites"]) == 1
    headers, body = _join(client, created["link"], "Dee Spatch")
    assert body["user"]["role"] == "editor" and body["user"]["email"] == "dispatch@example.com"
    assert body["company"]["id"] == client.get("/api/auth/me", headers=auth).json()["company"]["id"]

    team_view = client.get("/api/team", headers=auth).json()
    assert [(m["full_name"], m["role"]) for m in team_view["members"]] == [("Test Owner", "owner"), ("Dee Spatch", "editor")]
    assert team_view["invites"] == []
    # Used link doesn't work again; the new person can sign in normally
    assert client.get(f"/api/auth/invite/{token}").status_code == 404
    login = client.post("/api/auth/login", json={"email": "dispatch@example.com", "password": "secret123"})
    assert login.status_code == 200
    # Non-admins see the team but not the invites
    assert client.get("/api/team", headers=headers).json()["invites"] == []


def test_invite_rules(client, auth):
    me = client.get("/api/auth/me", headers=auth).json()["user"]["email"]
    res = client.post("/api/team/invites", headers=auth, json={"email": me, "role": "editor"})
    assert res.status_code == 409 and "your team" in res.json()["detail"]
    assert client.post("/api/team/invites", headers=auth, json={"email": "x@example.com", "role": "owner"}).status_code == 422
    assert client.post("/api/team/invites", headers=auth, json={"email": "nope", "role": "viewer"}).status_code == 422

    first = _invite(client, auth, "twice@example.com", "viewer")
    second = _invite(client, auth, "twice@example.com", "admin")  # replaces the first
    invites = client.get("/api/team", headers=auth).json()["invites"]
    assert [(i["email"], i["role"]) for i in invites] == [("twice@example.com", "admin")]
    assert client.get(f"/api/auth/invite/{first['link'].rsplit('/', 1)[1]}").status_code == 404

    # Resend gives a new link; the old one stops working
    resent = client.post(f"/api/team/invites/{second['invite']['id']}/resend", headers=auth).json()
    assert resent["link"] != second["link"]
    assert client.get(f"/api/auth/invite/{second['link'].rsplit('/', 1)[1]}").status_code == 404
    assert client.get(f"/api/auth/invite/{resent['link'].rsplit('/', 1)[1]}").status_code == 200

    # Cancel
    assert client.delete(f"/api/team/invites/{second['invite']['id']}", headers=auth).status_code == 204
    assert client.get(f"/api/auth/invite/{resent['link'].rsplit('/', 1)[1]}").status_code == 404


def test_expired_invite(client, auth):
    created = _invite(client, auth, "late@example.com")
    with SessionLocal() as db:
        inv = db.get(Invite, created["invite"]["id"])
        inv.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    token = created["link"].rsplit("/", 1)[1]
    assert client.get(f"/api/auth/invite/{token}").status_code == 404
    res = client.post("/api/auth/accept-invite", json={"token": token, "full_name": "Late", "password": "secret123"})
    assert res.status_code == 404


def test_what_each_role_can_do(client, auth):
    viewer, _ = _join(client, _invite(client, auth, "viewer1@example.com", "viewer")["link"])
    editor, _ = _join(client, _invite(client, auth, "editor1@example.com", "editor")["link"])
    admin, _ = _join(client, _invite(client, auth, "admin1@example.com", "admin")["link"])
    driver = {"first_name": "Ann", "last_name": "Lee"}

    # Viewer: read only
    assert client.get("/api/drivers", headers=viewer).status_code == 200
    res = client.post("/api/drivers", headers=viewer, json=driver)
    assert res.status_code == 403 and "editor" in res.json()["detail"]
    assert client.post("/api/trucks", headers=viewer, json={"unit_number": "1"}).status_code == 403

    # Editor: drivers, trucks, documents; not team or settings
    d = client.post("/api/drivers", headers=editor, json=driver).json()
    assert client.put(f"/api/drivers/{d['id']}", headers=editor, json={**d, "phone": "555"}).status_code == 200
    assert client.delete(f"/api/drivers/{d['id']}", headers=viewer).status_code == 403
    assert client.delete(f"/api/drivers/{d['id']}", headers=editor).status_code == 204
    assert client.put("/api/company", headers=editor, json={"name": "Hacked"}).status_code == 403
    assert client.put("/api/reminders", headers=editor, json={"enabled": False, "days": [30]}).status_code == 403
    assert client.post("/api/team/invites", headers=editor, json={"email": "e2@example.com"}).status_code == 403

    # Admin: team and settings
    assert client.post("/api/team/invites", headers=admin, json={"email": "a2@example.com"}).status_code == 201
    assert client.put("/api/company", headers=admin, json={"name": "Renamed Co"}).status_code == 200


def test_change_role_and_remove(client, auth):
    editor, _ = _join(client, _invite(client, auth, "editor2@example.com")["link"])
    admin, _ = _join(client, _invite(client, auth, "admin2@example.com", "admin")["link"])
    editor_id = _member_id(client, auth, "editor2@example.com")
    admin_id = _member_id(client, auth, "admin2@example.com")
    owner_id = client.get("/api/auth/me", headers=auth).json()["user"]["id"]

    # Role change takes effect right away
    res = client.patch(f"/api/team/members/{editor_id}", headers=admin, json={"role": "viewer"})
    assert res.status_code == 200 and res.json()["role"] == "viewer"
    assert client.post("/api/drivers", headers=editor, json={"first_name": "A", "last_name": "B"}).status_code == 403

    # The owner can't be changed or removed; nobody changes or removes themselves
    assert client.patch(f"/api/team/members/{owner_id}", headers=admin, json={"role": "viewer"}).status_code == 400
    assert client.delete(f"/api/team/members/{owner_id}", headers=admin).status_code == 400
    assert client.patch(f"/api/team/members/{admin_id}", headers=admin, json={"role": "editor"}).status_code == 400
    assert client.delete(f"/api/team/members/{admin_id}", headers=admin).status_code == 400
    assert client.patch(f"/api/team/members/{editor_id}", headers=editor, json={"role": "admin"}).status_code == 403

    # Removed member is signed out
    assert client.delete(f"/api/team/members/{editor_id}", headers=auth).status_code == 204
    assert client.get("/api/drivers", headers=editor).status_code == 401
    activity = client.get("/api/activity", headers=auth)
    if activity.status_code == 200:
        assert any("Removed" in a["detail"] for a in activity.json())


def test_other_company_is_off_limits(client, auth):
    _join(client, _invite(client, auth, "mine@example.com")["link"])
    mine = _member_id(client, auth, "mine@example.com")
    other = client.post("/api/auth/register", json={"company_name": "Other Fleet", "full_name": "Other Owner",
                                                     "email": "team-other@example.com", "password": "secret123"})
    other = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.patch(f"/api/team/members/{mine}", headers=other, json={"role": "viewer"}).status_code == 404
    assert client.delete(f"/api/team/members/{mine}", headers=other).status_code == 404
    assert all(m["email"] != "mine@example.com" for m in client.get("/api/team", headers=other).json()["members"])


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_user", "alerts@example.com")
    monkeypatch.setattr(team, "send_email", lambda to, subject, text, html=None: sent.append((to, subject, text)))
    return sent


def test_invite_is_emailed(client, auth, outbox):
    created = _invite(client, auth, "emailed@example.com", "viewer")
    assert created["emailed"] is True
    to, subject, text = outbox[-1]
    assert to == ["emailed@example.com"] and "invited you" in subject and created["link"] in text and "Viewer" in text
