from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import reminders
from ..audit import log_action
from ..config import settings
from ..database import get_db
from ..models import Company, ReminderRun, User
from ..schemas import ReminderRunOut, ReminderSettings, ReminderStatusOut
from ..security import get_current_user

router = APIRouter(prefix="/api/reminders", tags=["reminders"])


def _status(db: Session, company: Company) -> ReminderStatusOut:
    return ReminderStatusOut(
        settings=reminders.get_settings(company),
        default_emails=reminders.owner_emails(db, company.id),
        email_configured=settings.smtp_configured,
        send_hour=settings.reminder_hour,
        pending=reminders.pending(db, company),
    )


@router.get("", response_model=ReminderStatusOut)
def get_reminders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _status(db, db.get(Company, user.company_id))


@router.put("", response_model=ReminderStatusOut)
def save_reminders(data: ReminderSettings, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    company = db.get(Company, user.company_id)
    reminders.save_settings(company, data)
    state = "on" if data.enabled else "off"
    who = ", ".join(data.emails) or "account owners"
    days = ", ".join(str(d) for d in data.days)
    log_action(db, user, "update", "company", company.id, f"Email reminders {state} (to {who}; {days} days before)")
    db.commit()
    return _status(db, company)


def _need_email():
    if not settings.smtp_configured:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Email isn't set up yet. Add the SMTP settings to backend/.env.")


@router.post("/send-now", response_model=ReminderRunOut)
async def send_now(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Send everything pending right away (doesn't wait for the daily email)."""
    _need_email()
    company = db.get(Company, user.company_id)
    run = await run_in_threadpool(reminders.send_reminders, db, company, "manual")
    if run.status == "failed":
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, run.detail)
    return run


@router.post("/test", response_model=ReminderRunOut)
async def send_test(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Send a test email to the reminder recipients."""
    _need_email()
    company = db.get(Company, user.company_id)
    run = await run_in_threadpool(reminders.send_test, db, company, reminders.recipients(db, company))
    if run.status == "failed":
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, run.detail)
    return run


@router.get("/history", response_model=list[ReminderRunOut])
def history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = (
        select(ReminderRun)
        .where(ReminderRun.company_id == user.company_id)
        .order_by(ReminderRun.created_at.desc(), ReminderRun.id.desc())
        .limit(30)
    )
    return db.scalars(q).all()
