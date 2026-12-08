"""Email reminders: steps, no double sends, daily job, settings and endpoints. No real email is sent."""

from datetime import date, datetime, timedelta

import pytest

from app import reminders
from app.config import settings
from app.database import SessionLocal
from app.mailer import EmailError
from app.models import Company, User
from app.reminders import step_for


@pytest.mark.parametrize("days_left,want", [
    (45, None), (30, "before-30"), (20, "before-30"), (14, "before-14"), (8, "before-14"),
    (7, "before-7"), (2, "before-7"), (1, "before-1"), (0, "today"),
    (-1, "overdue-0"), (-7, "overdue-0"), (-8, "overdue-1"), (-56, "overdue-7"), (-57, None),
])
def test_steps(days_left, want):
    assert step_for(days_left, [30, 14, 7, 1]) == want


@pytest.fixture
def outbox(monkeypatch):
    """Turn email 'on' and catch what would be sent."""
    sent = []
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_user", "alerts@example.com")
    monkeypatch.setattr(reminders, "send_email", lambda to, subject, text, html=None: sent.append((to, subject, text)))
    return sent


def _days(n: int) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


def _company_id(client, auth) -> int:
    return client.get("/api/auth/me", headers=auth).json()["company"]["id"]


def test_email_not_set_up(client, auth):
    body = client.get("/api/reminders", headers=auth).json()
    assert body["email_configured"] is False
    assert body["settings"] == {"enabled": True, "emails": [], "days": [30, 14, 7, 1]}
    assert body["default_emails"][0].endswith("@example.com")
    res = client.post("/api/reminders/send-now", headers=auth)
    assert res.status_code == 400 and "SMTP" in res.json()["detail"]


def test_send_now_sends_each_step_once(client, auth, outbox):
    client.post("/api/drivers", headers=auth, json={"first_name": "Ann", "last_name": "Lee", "cdl_expiry": _days(5)})
    client.post("/api/trucks", headers=auth, json={"unit_number": "7", "registration_expiry": _days(-3)})
    client.post("/api/trucks", headers=auth, json={"unit_number": "8", "insurance_expiry": _days(200)})  # not yet

    pending = client.get("/api/reminders", headers=auth).json()["pending"]
    assert [(p["item"], p["step"]) for p in pending] == [("Registration", "overdue-0"), ("CDL", "before-7")]

    res = client.post("/api/reminders/send-now", headers=auth)
    assert res.status_code == 200 and res.json()["status"] == "sent" and res.json()["items"] == 2
    to, subject, text = outbox[0]
    assert subject.startswith("FleetShield: 1 expired, 1 expiring soon")
    assert "Ann Lee" in text and "Truck #7" in text and "expires in 5 days" in text

    # Same steps are not sent again
    assert client.get("/api/reminders", headers=auth).json()["pending"] == []
    res = client.post("/api/reminders/send-now", headers=auth)
    assert res.json()["status"] == "nothing_due" and len(outbox) == 1

    history = client.get("/api/reminders/history", headers=auth).json()
    assert [h["status"] for h in history] == ["nothing_due", "sent"]


def test_renewed_item_starts_over(client, auth, outbox):
    d = client.post("/api/drivers", headers=auth, json={"first_name": "Bo", "last_name": "Ray", "medical_card_expiry": _days(3)}).json()
    client.post("/api/reminders/send-now", headers=auth)
    # Medical card renewed, but the new date is soon too: a new reminder is due.
    client.put(f"/api/drivers/{d['id']}", headers=auth, json={**d, "medical_card_expiry": _days(10)})
    assert [p["step"] for p in client.get("/api/reminders", headers=auth).json()["pending"]] == ["before-14"]


def test_settings(client, auth, outbox):
    bad = client.put("/api/reminders", headers=auth, json={"enabled": True, "emails": ["nope"], "days": [30]})
    assert bad.status_code == 422
    bad = client.put("/api/reminders", headers=auth, json={"enabled": True, "emails": [], "days": [0]})
    assert bad.status_code == 422
    res = client.put("/api/reminders", headers=auth, json={
        "enabled": True, "emails": ["Safety@Example.com", "safety@example.com", "ops@example.com"], "days": [7, 60, 7]})
    assert res.json()["settings"] == {"enabled": True, "emails": ["safety@example.com", "ops@example.com"], "days": [60, 7]}

    client.post("/api/trucks", headers=auth, json={"unit_number": "9", "annual_inspection_due": _days(45)})
    assert client.post("/api/reminders/test", headers=auth).json()["status"] == "sent"
    client.post("/api/reminders/send-now", headers=auth)
    assert outbox[-1][0] == ["safety@example.com", "ops@example.com"]
    assert "Truck #9" in outbox[-1][2]  # 45 days out, inside the 60-day setting


def test_daily_job(client, auth, outbox):
    cid = _company_id(client, auth)
    client.post("/api/drivers", headers=auth, json={"first_name": "Cy", "last_name": "Fox", "cdl_expiry": _days(1)})
    early = datetime.combine(date.today(), datetime.min.time()).replace(hour=settings.reminder_hour - 1)
    on_time = early.replace(hour=settings.reminder_hour)

    assert reminders.run_daily(early) == 0  # before the send hour
    before = len(outbox)
    reminders.run_daily(on_time)
    mine = [o for o in outbox[before:] if "Cy Fox" in o[2]]
    assert len(mine) == 1
    reminders.run_daily(on_time.replace(hour=on_time.hour + 1))  # later the same day: no second email
    assert len([o for o in outbox if "Cy Fox" in o[2]]) == 1
    with SessionLocal() as db:
        assert db.get(Company, cid).reminders_last_run == date.today()


def test_turned_off_company_gets_nothing(client, auth, outbox):
    client.put("/api/reminders", headers=auth, json={"enabled": False, "emails": [], "days": [30]})
    client.post("/api/drivers", headers=auth, json={"first_name": "Di", "last_name": "Oz", "cdl_expiry": _days(2)})
    with SessionLocal() as db:  # pretend the daily job hasn't run for anyone yet today
        db.query(Company).update({Company.reminders_last_run: None})
        db.commit()
    reminders.run_daily(datetime.now().replace(hour=max(settings.reminder_hour, 12)))
    assert not any("Di Oz" in o[2] for o in outbox)


def test_send_failure_is_reported(client, auth, monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_user", "alerts@example.com")

    def fail(*a, **k):
        raise EmailError("The email server rejected the SMTP username or password.")

    monkeypatch.setattr(reminders, "send_email", fail)
    client.post("/api/drivers", headers=auth, json={"first_name": "Ed", "last_name": "Po", "cdl_expiry": _days(3)})
    res = client.post("/api/reminders/send-now", headers=auth)
    assert res.status_code == 502 and "rejected" in res.json()["detail"]
    # Nothing was marked as sent, so it will be tried again
    assert len(client.get("/api/reminders", headers=auth).json()["pending"]) == 1


def test_html_is_escaped():
    company = Company(id=1, name="<Acme & Co>")
    item = reminders.ReminderItem(kind="document", entity_id=1, name="<b>x</b>", item="Permit",
                                  due_date=date.today(), days_left=0, status="due_soon", step="today",
                                  step_label="Expires today")
    subject, text, body = reminders.build_email(company, [item])
    assert "<b>x</b>" not in body and "&lt;b&gt;x&lt;/b&gt;" in body and "&lt;Acme &amp; Co&gt;" in body
    assert "1 expiring today" in subject


def test_owner_is_default_recipient(client, auth):
    with SessionLocal() as db:
        cid = _company_id(client, auth)
        owner = db.query(User).filter(User.company_id == cid).one()
        assert reminders.recipients(db, db.get(Company, cid)) == [owner.email]
