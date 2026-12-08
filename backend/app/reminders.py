"""Daily reminders about expiring and expired items, by email and Telegram.

Each company gets at most one summary a day per channel. Every item is reminded once per
step: each "days before" setting (default 30, 14, 7 and 1), the day it expires, then weekly
for 8 weeks while still expired. Each channel remembers on its own what it delivered, so a
failed email doesn't stop Telegram (or the other way round). A step that was missed (server
off, item added late) is caught up the next time; a renewed item (new expiry date) starts over.
"""

from __future__ import annotations

import html
import logging
import secrets
import threading
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from . import telegram
from .alerts import collect_alerts
from .config import settings
from .database import SessionLocal
from .mailer import EmailError, send_email
from .models import Company, ReminderDelivery, ReminderRun, TelegramChat, User
from .schemas import Alert, ReminderItem, ReminderSettings

log = logging.getLogger("fleetshield.reminders")

OVERDUE_WEEKS = 8
DEFAULT_DAYS = [30, 14, 7, 1]
LINK_MINUTES = 30  # how long a "Connect Telegram" link works


# ---------- Settings ----------

def get_settings(company: Company) -> ReminderSettings:
    days = [int(d) for d in (company.reminder_days or "").split(",") if d.strip().isdigit()]
    emails = [e for e in (company.reminder_emails or "").split(",") if e.strip()]
    return ReminderSettings(
        enabled=company.reminders_enabled is not False,
        email_enabled=company.reminder_email_enabled is not False,
        emails=emails,
        days=days or DEFAULT_DAYS,
    )


def save_settings(company: Company, data: ReminderSettings) -> None:
    company.reminders_enabled = data.enabled
    company.reminder_email_enabled = data.email_enabled
    company.reminder_emails = ",".join(data.emails) or None
    company.reminder_days = ",".join(str(d) for d in data.days)


def owner_emails(db: Session, company_id: int) -> list[str]:
    users = db.scalars(select(User).where(User.company_id == company_id).order_by(User.id)).all()
    owners = [u.email for u in users if u.role == "owner"]
    return owners or [u.email for u in users]


def recipients(db: Session, company: Company) -> list[str]:
    return get_settings(company).emails or owner_emails(db, company.id)


def telegram_chats(db: Session, company_id: int) -> list[TelegramChat]:
    return list(db.scalars(select(TelegramChat).where(TelegramChat.company_id == company_id).order_by(TelegramChat.id)))


def active_channels(db: Session, company: Company) -> list[str]:
    """Channels that will actually deliver for this company right now."""
    cfg = get_settings(company)
    if not cfg.enabled:
        return []
    out = []
    if settings.smtp_configured and cfg.email_enabled and recipients(db, company):
        out.append("email")
    if telegram.configured() and telegram_chats(db, company.id):
        out.append("telegram")
    return out


# ---------- Steps ----------

def step_for(days_left: int, days: list[int]) -> str | None:
    """Which reminder step an item is in today, or None if no reminder is due yet."""
    if days_left < 0:
        week = (-days_left - 1) // 7  # days 1-7 after expiry = week 0, days 8-14 = week 1...
        return f"overdue-{week}" if week < OVERDUE_WEEKS else None
    if days_left == 0:
        return "today"
    fitting = [d for d in sorted(days) if days_left <= d]
    return f"before-{fitting[0]}" if fitting else None


def step_label(step: str) -> str:
    kind, _, n = step.partition("-")
    if kind == "before":
        return f"{n}-day reminder"
    if kind == "today":
        return "Expires today"
    return f"Expired, weekly reminder {int(n) + 1}"


def pending(db: Session, company: Company, today: date | None = None,
            channels: list[str] | None = None) -> list[ReminderItem]:
    """Reminders not delivered yet on the given channels (default: the active ones, or email
    when none is active, so the page can still show what would be sent)."""
    today = today or date.today()
    channels = channels if channels is not None else (active_channels(db, company) or ["email"])
    cfg = get_settings(company)
    alerts = collect_alerts(db, company.id, max(cfg.days), today)
    delivered = {
        (r.channel, r.kind, r.entity_id, r.item, r.due_date, r.step)
        for r in db.scalars(select(ReminderDelivery).where(ReminderDelivery.company_id == company.id))
    }
    out = []
    for a in alerts:
        step = step_for(a.days_left, cfg.days)
        if not step:
            continue
        missing = [c for c in channels if (c, a.kind, a.entity_id, a.item, a.due_date, step) not in delivered]
        if missing:
            out.append(ReminderItem(**a.model_dump(), step=step, step_label=step_label(step), channels=missing))
    return out


# ---------- Messages ----------

def _when(a: Alert) -> str:
    if a.days_left < 0:
        n = -a.days_left
        return f"expired {n} day{'s' if n != 1 else ''} ago"
    if a.days_left == 0:
        return "expires today"
    return f"expires in {a.days_left} day{'s' if a.days_left != 1 else ''}"


def _groups(items: list[ReminderItem]):
    return [
        ("Expired", [i for i in items if i.days_left < 0], "#dc3f3f", "🔴"),
        ("Expires today", [i for i in items if i.days_left == 0], "#e8930c", "🟠"),
        ("Coming up", [i for i in items if i.days_left > 0], "#20b26b", "🟢"),
    ]


def summary(items: list[ReminderItem]) -> str:
    counts = {
        "expired": sum(i.days_left < 0 for i in items),
        "expiring today": sum(i.days_left == 0 for i in items),
        "expiring soon": sum(i.days_left > 0 for i in items),
    }
    return ", ".join(f"{n} {label}" for label, n in counts.items() if n)


def build_email(company: Company, items: list[ReminderItem]) -> tuple[str, str, str]:
    subject = f"FleetShield: {summary(items)} – {company.name}"
    link = settings.app_url.rstrip("/") + "/app"

    text_lines = [f"Hello from FleetShield. These items for {company.name} need attention:", ""]
    for title, group, _, _ in _groups(items):
        if group:
            text_lines.append(f"{title}:")
            text_lines += [f"  - {i.item}: {i.name}, {_when(i)} ({i.due_date:%b %d, %Y})" for i in group]
            text_lines.append("")
    text_lines += [f"Open FleetShield: {link}", "",
                   "You get this email because reminders are on for your company. "
                   "Change who gets them, or turn them off, on the Reminders page."]

    rows = []
    for title, group, color, _ in _groups(items):
        if not group:
            continue
        rows.append(
            f'<tr><td colspan="3" style="padding:16px 0 6px;font:700 12px Arial,sans-serif;'
            f'letter-spacing:.08em;text-transform:uppercase;color:{color}">{title}</td></tr>'
        )
        for i in group:
            rows.append(
                '<tr>'
                f'<td style="padding:8px 10px;border-left:3px solid {color};background:#f7f9fa;'
                f'font:600 14px Arial,sans-serif;color:#1f2b35">{html.escape(i.item)}</td>'
                f'<td style="padding:8px 10px;background:#f7f9fa;font:14px Arial,sans-serif;color:#1f2b35">'
                f'{html.escape(i.name)}</td>'
                f'<td style="padding:8px 10px;background:#f7f9fa;font:14px Arial,sans-serif;color:#4b5761;'
                f'white-space:nowrap">{_when(i)}<br><small>{i.due_date:%b %d, %Y}</small></td>'
                '</tr>'
                '<tr><td colspan="3" style="height:4px"></td></tr>'
            )
    body = f"""<!DOCTYPE html><html><body style="margin:0;background:#f4f6f8;padding:24px 12px">
<table role="presentation" width="100%" style="max-width:600px;margin:0 auto;background:#fff;border-top:4px solid #20b26b">
<tr><td style="padding:24px 28px">
<div style="font:800 20px Arial,sans-serif;color:#17222b">Fleet<span style="color:#20b26b">Shield</span></div>
<p style="font:15px Arial,sans-serif;color:#4b5761;margin:14px 0 4px">
These items for <b style="color:#1f2b35">{html.escape(company.name)}</b> need attention:</p>
<table role="presentation" width="100%" style="border-collapse:collapse">{''.join(rows)}</table>
<p style="margin:24px 0 8px"><a href="{html.escape(link)}" style="display:inline-block;padding:12px 22px;
background:#20b26b;color:#fff;font:700 13px Arial,sans-serif;letter-spacing:.06em;text-transform:uppercase;
text-decoration:none">Open FleetShield</a></p>
<p style="font:12px Arial,sans-serif;color:#8a959e;margin:20px 0 0">You get this email because reminders are on
for your company. Change who gets them, or turn them off, on the Reminders page.</p>
</td></tr></table></body></html>"""
    return subject, "\n".join(text_lines), body


def build_telegram(company: Company, items: list[ReminderItem]) -> str:
    lines = [f"🛡 <b>FleetShield</b> · {html.escape(company.name)}", html.escape(summary(items).capitalize()), ""]
    for title, group, _, dot in _groups(items):
        if group:
            lines.append(f"{dot} <b>{title}</b>")
            lines += [f"• <b>{html.escape(i.item)}</b>: {html.escape(i.name)}, {_when(i)} ({i.due_date:%b %d, %Y})"
                      for i in group]
            lines.append("")
    lines.append(f"Open FleetShield: {html.escape(settings.app_url.rstrip('/') + '/app')}")
    return "\n".join(lines)


# ---------- Sending ----------

def _deliver_telegram(db: Session, company: Company, text: str) -> tuple[int, list[str]]:
    """Send to every connected chat. Returns (chats reached, error messages). Chats that
    blocked or removed the bot are disconnected."""
    ok, errors = 0, []
    for chat in telegram_chats(db, company.id):
        try:
            telegram.send_message(chat.chat_id, text)
            ok += 1
        except telegram.ChatGone:
            log.info("Telegram chat %s is gone; disconnecting it", chat.id)
            errors.append(f"{chat.title} can't be reached anymore (bot blocked or removed), so it was disconnected.")
            db.delete(chat)
        except telegram.TelegramError as exc:
            errors.append(f"{chat.title}: {exc}")
    return ok, errors


def _send_channel(db: Session, company: Company, channel: str, trigger: str, today: date | None) -> ReminderRun:
    items = pending(db, company, today, [channel])
    run = ReminderRun(company_id=company.id, channel=channel, trigger=trigger, items=len(items))
    if channel == "email":
        to = recipients(db, company)
        run.recipients = ", ".join(to)
    else:
        run.recipients = ", ".join(c.title for c in telegram_chats(db, company.id))

    if not items:
        run.status, run.detail = "nothing_due", "Nothing new to remind about."
    elif channel == "email":
        subject, text, body = build_email(company, items)
        try:
            send_email(to, subject, text, body)
            run.status, run.detail = "sent", subject
        except EmailError as exc:
            run.status, run.detail = "failed", str(exc)
    else:
        reached, errors = _deliver_telegram(db, company, build_telegram(company, items))
        run.status = "sent" if reached else "failed"
        run.detail = " ".join(errors) if errors else f"FleetShield: {summary(items)}"

    if run.status == "sent":
        for i in items:
            db.add(ReminderDelivery(company_id=company.id, channel=channel, kind=i.kind, entity_id=i.entity_id,
                                    item=i.item, due_date=i.due_date, step=i.step))
    db.add(run)
    db.commit()
    return run


def send_reminders(db: Session, company: Company, trigger: str, today: date | None = None) -> list[ReminderRun]:
    """Send everything pending on every active channel. One history row per channel."""
    return [_send_channel(db, company, ch, trigger, today) for ch in active_channels(db, company)]


def send_test(db: Session, company: Company, channel: str) -> ReminderRun:
    run = ReminderRun(company_id=company.id, channel=channel, trigger="test", items=0)
    if channel == "email":
        to = recipients(db, company)
        run.recipients = ", ".join(to)
        try:
            send_email(
                to,
                f"FleetShield test email – {company.name}",
                "This is a test from FleetShield. Email reminders can reach this address.",
                '<p style="font:15px Arial,sans-serif">This is a test from <b>FleetShield</b>. '
                "Email reminders can reach this address.</p>",
            )
            run.status, run.detail = "sent", "Test email"
        except EmailError as exc:
            run.status, run.detail = "failed", str(exc)
    else:
        run.recipients = ", ".join(c.title for c in telegram_chats(db, company.id))
        text = f"🛡 <b>FleetShield</b> · {html.escape(company.name)}\nThis is a test. Reminders will arrive in this chat."
        reached, errors = _deliver_telegram(db, company, text)
        run.status = "sent" if reached else "failed"
        run.detail = " ".join(errors) if errors else "Test message"
    db.add(run)
    db.commit()
    return run


def run_daily(now: datetime | None = None) -> int:
    """Send today's reminders for every company that hasn't had them yet. Returns how many
    channel messages were sent."""
    now = now or datetime.now()
    if now.hour < settings.reminder_hour or not (settings.smtp_configured or telegram.configured()):
        return 0
    today = now.date()
    sent = 0
    with SessionLocal() as db:
        ids = db.scalars(select(Company.id).where(
            Company.reminders_enabled.is_not(False),
            or_(Company.reminders_last_run.is_(None), Company.reminders_last_run < today),
        )).all()
        for company_id in ids:
            # Claim today's run first, so two server processes never both send it.
            claimed = db.execute(
                update(Company)
                .where(Company.id == company_id,
                       or_(Company.reminders_last_run.is_(None), Company.reminders_last_run < today))
                .values(reminders_last_run=today)
            ).rowcount
            db.commit()
            if claimed != 1:
                continue
            company = db.get(Company, company_id)
            try:
                runs = send_reminders(db, company, "daily", today)
            except Exception:
                log.exception("Reminders failed for company %s", company_id)
                db.rollback()
                continue
            for run in runs:
                if run.status == "nothing_due":  # keep the history about messages, not quiet days
                    db.delete(run)
                elif run.status == "sent":
                    sent += 1
                else:
                    log.warning("Reminder %s for company %s failed: %s", run.channel, company_id, run.detail)
            db.commit()
    return sent


# ---------- Connecting Telegram chats ----------

def new_link_code(db: Session, company: Company) -> tuple[str, datetime]:
    code = secrets.token_urlsafe(12)  # letters, digits, - and _ (allowed in t.me start links)
    expires = datetime.now(timezone.utc) + timedelta(minutes=LINK_MINUTES)
    company.telegram_link_code, company.telegram_link_expires = code, expires
    db.commit()
    return code, expires


def _chat_title(chat: dict) -> str:
    if chat.get("title"):
        return chat["title"][:200]
    name = " ".join(x for x in (chat.get("first_name"), chat.get("last_name")) if x)
    return (name or ("@" + chat["username"] if chat.get("username") else "Telegram chat"))[:200]


def handle_update(db: Session, update: dict) -> str | None:
    """React to one Telegram update. Returns the reply text sent (for tests), if any."""
    member = update.get("my_chat_member")
    if member:  # the bot was removed from a group, or a person blocked it
        if member["new_chat_member"]["status"] in ("left", "kicked"):
            db.execute(delete(TelegramChat).where(TelegramChat.chat_id == member["chat"]["id"]))
            db.commit()
        return None

    message = update.get("message") or {}
    text = (message.get("text") or "").strip()
    chat = message.get("chat")
    if not chat or not text.startswith("/"):
        return None
    command, _, arg = text.partition(" ")
    command = command.split("@")[0].lower()
    arg = arg.strip()

    if command == "/start" and arg:
        company = db.scalar(select(Company).where(Company.telegram_link_code == arg))
        expires = company.telegram_link_expires if company else None
        if expires and expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if not company or not expires or expires < datetime.now(timezone.utc):
            reply = ("This link has expired or was already used. In FleetShield, open Reminders and "
                     "click Connect Telegram to get a new one.")
        else:
            company.telegram_link_code = company.telegram_link_expires = None
            exists = db.scalar(select(TelegramChat).where(TelegramChat.company_id == company.id,
                                                          TelegramChat.chat_id == chat["id"]))
            if not exists:
                db.add(TelegramChat(company_id=company.id, chat_id=chat["id"], title=_chat_title(chat),
                                    kind=chat.get("type", "private")))
            db.commit()
            reply = (f"✅ Connected to <b>{html.escape(company.name)}</b>. FleetShield reminders about "
                     "expiring CDLs, medical cards, registrations and documents will arrive here.\n"
                     "Send /stop to stop them.")
    elif command == "/start":
        reply = ("Hi! I send FleetShield reminders. To connect this chat, open FleetShield, go to "
                 "Reminders and click Connect Telegram.")
    elif command == "/stop":
        removed = db.execute(delete(TelegramChat).where(TelegramChat.chat_id == chat["id"])).rowcount
        db.commit()
        reply = "Stopped. This chat won't get FleetShield reminders anymore." if removed else \
            "This chat isn't connected to FleetShield."
    else:
        return None
    try:
        telegram.call("sendMessage", chat_id=chat["id"], text=reply, parse_mode="HTML")
    except telegram.TelegramError as exc:
        log.info("Couldn't reply in Telegram: %s", exc)
    return reply


# ---------- Background jobs ----------

_stop = threading.Event()


def _reminder_loop() -> None:
    if not (settings.smtp_configured or telegram.configured()):
        log.info("Reminders are off: no SMTP or Telegram settings in backend/.env")
    wait = 10  # first check shortly after startup
    while not _stop.wait(wait):
        wait = 300
        try:
            run_daily()
        except Exception:
            log.exception("Reminder check failed")


def _telegram_loop() -> None:
    """Read the bot's messages (long polling), so people can connect chats with /start."""
    offset = None
    while not _stop.is_set():
        try:
            updates = telegram.call("getUpdates", http_timeout=35, timeout=25, offset=offset,
                                    allowed_updates=["message", "my_chat_member"])
        except telegram.TelegramError as exc:
            log.warning("Telegram polling: %s", exc)
            _stop.wait(30)
            continue
        for upd in updates:
            offset = upd["update_id"] + 1
            try:
                with SessionLocal() as db:
                    handle_update(db, upd)
            except Exception:
                log.exception("Couldn't handle a Telegram update")


def start_scheduler() -> None:
    _stop.clear()
    threading.Thread(target=_reminder_loop, name="reminders", daemon=True).start()
    if telegram.configured() and settings.telegram_polling:
        threading.Thread(target=_telegram_loop, name="telegram", daemon=True).start()


def stop_scheduler() -> None:
    _stop.set()
