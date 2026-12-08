"""Email and Telegram reminders: steps, no double sends, daily job, settings and endpoints. No real email is sent."""

from datetime import date, datetime, timedelta

import pytest

from app import reminders, telegram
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
    assert body["settings"] == {"enabled": True, "email_enabled": True, "emails": [], "days": [30, 14, 7, 1]}
    assert body["telegram"] == {"configured": False, "bot_username": None, "chats": []}
    assert body["default_emails"][0].endswith("@example.com")
    res = client.post("/api/reminders/send-now", headers=auth)
    assert res.status_code == 400 and "No reminder channel" in res.json()["detail"]


def test_send_now_sends_each_step_once(client, auth, outbox):
    client.post("/api/drivers", headers=auth, json={"first_name": "Ann", "last_name": "Lee", "cdl_expiry": _days(5)})
    client.post("/api/trucks", headers=auth, json={"unit_number": "7", "registration_expiry": _days(-3)})
    client.post("/api/trucks", headers=auth, json={"unit_number": "8", "insurance_expiry": _days(200)})  # not yet

    pending = client.get("/api/reminders", headers=auth).json()["pending"]
    assert [(p["item"], p["step"]) for p in pending] == [("Registration", "overdue-0"), ("CDL", "before-7")]

    res = client.post("/api/reminders/send-now", headers=auth)
    [run] = res.json()
    assert res.status_code == 200 and run["status"] == "sent" and run["items"] == 2 and run["channel"] == "email"
    to, subject, text = outbox[0]
    assert subject.startswith("FleetShield: 1 expired, 1 expiring soon")
    assert "Ann Lee" in text and "Truck #7" in text and "expires in 5 days" in text

    # Same steps are not sent again
    assert client.get("/api/reminders", headers=auth).json()["pending"] == []
    res = client.post("/api/reminders/send-now", headers=auth)
    assert res.json()[0]["status"] == "nothing_due" and len(outbox) == 1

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
    assert res.json()["settings"] == {"enabled": True, "email_enabled": True,
                                      "emails": ["safety@example.com", "ops@example.com"], "days": [60, 7]}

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


# ---------- Telegram ----------

class Calls(list):
    pass


def _connect(client, auth, chat_id: int, chat: dict | None = None) -> str:
    link = client.post("/api/reminders/telegram/link", headers=auth).json()
    assert link["url"].startswith("https://t.me/FleetShieldTestBot?start=")
    code = link["url"].split("start=")[1]
    assert link["group_url"].endswith("startgroup=" + code)
    chat = chat or {"id": chat_id, "type": "private", "first_name": "Sam", "last_name": "Dispatch"}
    with SessionLocal() as db:
        return reminders.handle_update(db, {"update_id": 1, "message": {"text": f"/start {code}", "chat": chat}})


@pytest.fixture
def tg_calls(monkeypatch):
    calls = Calls()
    calls.gone = set()

    def fake_call(method, http_timeout=20, **params):
        calls.append((method, params))
        if method == "getMe":
            return {"username": "FleetShieldTestBot"}
        if method == "sendMessage" and params["chat_id"] in calls.gone:
            raise telegram.ChatGone("Forbidden: bot was blocked by the user")
        return {"message_id": 1}

    monkeypatch.setattr(settings, "telegram_bot_token", "123:test")
    monkeypatch.setattr(telegram, "call", fake_call)
    monkeypatch.setattr(telegram, "_bot_username", None)
    return calls


def test_telegram_not_set_up(client, auth):
    assert client.post("/api/reminders/telegram/link", headers=auth).status_code == 400
    assert client.post("/api/reminders/telegram/test", headers=auth).status_code == 400


def test_telegram_connect_and_send(client, auth, tg_calls):
    reply = _connect(client, auth, 5001)
    assert reply.startswith("✅ Connected to")
    status = client.get("/api/reminders", headers=auth).json()["telegram"]
    assert status["configured"] and status["bot_username"] == "FleetShieldTestBot"
    assert [(c["title"], c["kind"]) for c in status["chats"]] == [("Sam Dispatch", "private")]

    # The link works once
    with SessionLocal() as db:
        cid = _company_id(client, auth)
        assert db.get(Company, cid).telegram_link_code is None

    client.post("/api/drivers", headers=auth, json={"first_name": "Tia", "last_name": "<Ng>", "cdl_expiry": _days(-2)})
    pending = client.get("/api/reminders", headers=auth).json()["pending"]
    assert [p["channels"] for p in pending] == [["telegram"]]  # email isn't set up in tests

    assert client.post("/api/reminders/telegram/test", headers=auth).json()["status"] == "sent"
    [run] = client.post("/api/reminders/send-now", headers=auth).json()
    assert run["channel"] == "telegram" and run["status"] == "sent" and run["recipients"] == "Sam Dispatch"
    sent = [p for m, p in tg_calls if m == "sendMessage" and p["chat_id"] == 5001]
    assert "Tia &lt;Ng&gt;" in sent[-1]["text"] and "🔴 <b>Expired</b>" in sent[-1]["text"]
    assert client.get("/api/reminders", headers=auth).json()["pending"] == []


def test_email_and_telegram_are_tracked_separately(client, auth, outbox, tg_calls):
    client.post("/api/drivers", headers=auth, json={"first_name": "Uma", "last_name": "Vo", "cdl_expiry": _days(4)})
    [run] = client.post("/api/reminders/send-now", headers=auth).json()  # only email so far
    assert run["channel"] == "email"
    _connect(client, auth, 5002)
    pending = client.get("/api/reminders", headers=auth).json()["pending"]
    assert [p["channels"] for p in pending] == [["telegram"]]
    runs = client.post("/api/reminders/send-now", headers=auth).json()
    assert [(r["channel"], r["status"]) for r in runs] == [("email", "nothing_due"), ("telegram", "sent")]

    # Email turned off: only Telegram is used
    client.put("/api/reminders", headers=auth, json={"enabled": True, "email_enabled": False, "emails": [], "days": [30]})
    client.post("/api/trucks", headers=auth, json={"unit_number": "77", "registration_expiry": _days(20)})
    runs = client.post("/api/reminders/send-now", headers=auth).json()
    assert [(r["channel"], r["status"]) for r in runs] == [("telegram", "sent")]


def test_telegram_blocked_chat_is_disconnected(client, auth, tg_calls):
    _connect(client, auth, 5003)
    _connect(client, auth, 5004, {"id": 5004, "type": "supergroup", "title": "Safety team"})
    tg_calls.gone.add(5003)
    client.post("/api/drivers", headers=auth, json={"first_name": "Vic", "last_name": "Wu", "cdl_expiry": _days(1)})
    [run] = client.post("/api/reminders/send-now", headers=auth).json()
    assert run["status"] == "sent" and "disconnected" in run["detail"]  # the group still got it
    chats = client.get("/api/reminders", headers=auth).json()["telegram"]["chats"]
    assert [c["title"] for c in chats] == ["Safety team"]

    # Removing the bot from the group disconnects it too
    with SessionLocal() as db:
        reminders.handle_update(db, {"update_id": 2, "my_chat_member": {
            "chat": {"id": 5004, "type": "supergroup"}, "new_chat_member": {"status": "left"}}})
    assert client.get("/api/reminders", headers=auth).json()["telegram"]["chats"] == []


def test_telegram_commands(client, auth, tg_calls):
    with SessionLocal() as db:
        def say(text, chat_id=5005):
            return reminders.handle_update(db, {"update_id": 3, "message": {
                "text": text, "chat": {"id": chat_id, "type": "private", "first_name": "Al"}}})
        assert "expired" in say("/start bogus-code")
        assert "Connect Telegram" in say("/start")
        assert "isn't connected" in say("/stop")
        assert say("hello") is None
    _connect(client, auth, 5005)
    with SessionLocal() as db:
        assert "Stopped" in reminders.handle_update(db, {"update_id": 4, "message": {
            "text": "/stop@FleetShieldTestBot", "chat": {"id": 5005, "type": "private"}}})
    assert client.get("/api/reminders", headers=auth).json()["telegram"]["chats"] == []


def test_telegram_disconnect_endpoint(client, auth, tg_calls):
    _connect(client, auth, 5006)
    chat = client.get("/api/reminders", headers=auth).json()["telegram"]["chats"][0]
    other = client.post("/api/auth/register", json={"company_name": "Other Co", "full_name": "Other Owner", "email": "tg-other@example.com",
                                                     "password": "secret123"}).json()["access_token"]
    assert client.delete(f"/api/reminders/telegram/chats/{chat['id']}",
                         headers={"Authorization": f"Bearer {other}"}).status_code == 404
    assert client.delete(f"/api/reminders/telegram/chats/{chat['id']}", headers=auth).status_code == 204
    assert client.get("/api/reminders", headers=auth).json()["telegram"]["chats"] == []


def test_telegram_message_split():
    parts = telegram.split_message("\n".join(["x" * 100] * 100), limit=1000)
    assert all(len(p) <= 1000 for p in parts) and "".join(parts).count("x") == 10_000
