"""Daily email reminders about expiring and expired items.

Each company gets at most one summary email a day. Every item is reminded once per step:
each "days before" setting (default 30, 14, 7 and 1), the day it expires, then weekly for
8 weeks while still expired. A step that was missed (server off, item added late) is
caught up the next time, and a renewed item (new expiry date) starts over.
"""

from __future__ import annotations

import html
import logging
import threading
from datetime import date, datetime

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from .alerts import collect_alerts
from .config import settings
from .database import SessionLocal
from .mailer import EmailError, send_email
from .models import Company, ReminderRun, ReminderSent, User
from .schemas import Alert, ReminderItem, ReminderSettings

log = logging.getLogger("fleetshield.reminders")

OVERDUE_WEEKS = 8
DEFAULT_DAYS = [30, 14, 7, 1]


# ---------- Settings ----------

def get_settings(company: Company) -> ReminderSettings:
    days = [int(d) for d in (company.reminder_days or "").split(",") if d.strip().isdigit()]
    emails = [e for e in (company.reminder_emails or "").split(",") if e.strip()]
    return ReminderSettings(
        enabled=company.reminders_enabled is not False,
        emails=emails,
        days=days or DEFAULT_DAYS,
    )


def save_settings(company: Company, data: ReminderSettings) -> None:
    company.reminders_enabled = data.enabled
    company.reminder_emails = ",".join(data.emails) or None
    company.reminder_days = ",".join(str(d) for d in data.days)


def owner_emails(db: Session, company_id: int) -> list[str]:
    users = db.scalars(select(User).where(User.company_id == company_id).order_by(User.id)).all()
    owners = [u.email for u in users if u.role == "owner"]
    return owners or [u.email for u in users]


def recipients(db: Session, company: Company) -> list[str]:
    return get_settings(company).emails or owner_emails(db, company.id)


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


def pending(db: Session, company: Company, today: date | None = None) -> list[ReminderItem]:
    """Items the next reminder email would include (steps not emailed yet)."""
    today = today or date.today()
    cfg = get_settings(company)
    alerts = collect_alerts(db, company.id, max(cfg.days), today)
    sent = {
        (r.kind, r.entity_id, r.item, r.due_date, r.step)
        for r in db.scalars(select(ReminderSent).where(ReminderSent.company_id == company.id))
    }
    out = []
    for a in alerts:
        step = step_for(a.days_left, cfg.days)
        if step and (a.kind, a.entity_id, a.item, a.due_date, step) not in sent:
            out.append(ReminderItem(**a.model_dump(), step=step, step_label=step_label(step)))
    return out


# ---------- The email ----------

def _when(a: Alert) -> str:
    if a.days_left < 0:
        n = -a.days_left
        return f"expired {n} day{'s' if n != 1 else ''} ago"
    if a.days_left == 0:
        return "expires today"
    return f"expires in {a.days_left} day{'s' if a.days_left != 1 else ''}"


def build_email(company: Company, items: list[ReminderItem]) -> tuple[str, str, str]:
    expired = [i for i in items if i.days_left < 0]
    today = [i for i in items if i.days_left == 0]
    soon = [i for i in items if i.days_left > 0]
    parts = []
    if expired:
        parts.append(f"{len(expired)} expired")
    if today:
        parts.append(f"{len(today)} expiring today")
    if soon:
        parts.append(f"{len(soon)} expiring soon")
    subject = f"FleetShield: {', '.join(parts)} – {company.name}"

    groups = [("Expired", expired, "#dc3f3f"), ("Expires today", today, "#e8930c"), ("Coming up", soon, "#20b26b")]
    link = settings.app_url.rstrip("/") + "/app"

    text_lines = [f"Hello from FleetShield. These items for {company.name} need attention:", ""]
    for title, group, _ in groups:
        if group:
            text_lines.append(f"{title}:")
            text_lines += [f"  - {i.item}: {i.name}, {_when(i)} ({i.due_date:%b %d, %Y})" for i in group]
            text_lines.append("")
    text_lines += [f"Open FleetShield: {link}", "",
                   "You get this email because reminders are on for your company. "
                   "Change who gets them, or turn them off, on the Reminders page."]

    rows = []
    for title, group, color in groups:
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


# ---------- Sending ----------

def send_reminders(db: Session, company: Company, trigger: str, today: date | None = None) -> ReminderRun:
    """Email everything pending to the company's recipients and remember what was sent."""
    items = pending(db, company, today)
    to = recipients(db, company)
    run = ReminderRun(company_id=company.id, trigger=trigger, items=len(items), recipients=", ".join(to))
    if not items:
        run.status, run.detail = "nothing_due", "Nothing new to remind about."
    elif not to:
        run.status, run.detail = "failed", "No one to send to. Add an email address."
    else:
        subject, text, body = build_email(company, items)
        try:
            send_email(to, subject, text, body)
        except EmailError as exc:
            run.status, run.detail = "failed", str(exc)
        else:
            run.status, run.detail = "sent", subject
            for i in items:
                db.add(ReminderSent(company_id=company.id, kind=i.kind, entity_id=i.entity_id, item=i.item,
                                    due_date=i.due_date, step=i.step))
    db.add(run)
    db.commit()
    return run


def send_test(db: Session, company: Company, to: list[str]) -> ReminderRun:
    run = ReminderRun(company_id=company.id, trigger="test", items=0, recipients=", ".join(to))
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
    db.add(run)
    db.commit()
    return run


def run_daily(now: datetime | None = None) -> int:
    """Send today's email for every company that hasn't had one yet. Returns how many were sent."""
    now = now or datetime.now()
    if now.hour < settings.reminder_hour or not settings.smtp_configured:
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
                run = send_reminders(db, company, "daily", today)
            except Exception:
                log.exception("Reminders failed for company %s", company_id)
                db.rollback()
                continue
            if run.status == "nothing_due":  # keep the history about emails, not quiet days
                db.delete(run)
                db.commit()
            elif run.status == "sent":
                sent += 1
            else:
                log.warning("Reminder email for company %s failed: %s", company_id, run.detail)
    return sent


_stop = threading.Event()


def start_scheduler() -> None:
    """Check every 5 minutes whether today's emails are due (they go out once a day)."""
    def loop():
        if not settings.smtp_configured:
            log.info("Email reminders are off: SMTP settings are not in backend/.env")
        wait = 10  # first check shortly after startup
        while not _stop.wait(wait):
            wait = 300
            try:
                run_daily()
            except Exception:
                log.exception("Reminder check failed")

    _stop.clear()
    threading.Thread(target=loop, name="reminders", daemon=True).start()


def stop_scheduler() -> None:
    _stop.set()
