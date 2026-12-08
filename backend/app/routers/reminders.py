from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import reminders, telegram
from ..audit import log_action
from ..config import settings
from ..database import get_db
from ..models import Company, ReminderRun, TelegramChat, User
from ..schemas import (ReminderRunOut, ReminderSettings, ReminderStatusOut, TelegramChatOut, TelegramLinkOut,
                       TelegramStatus)
from ..security import get_current_user

router = APIRouter(prefix="/api/reminders", tags=["reminders"])


def _status(db: Session, company: Company) -> ReminderStatusOut:
    return ReminderStatusOut(
        settings=reminders.get_settings(company),
        default_emails=reminders.owner_emails(db, company.id),
        email_configured=settings.smtp_configured,
        telegram=TelegramStatus(
            configured=telegram.configured(),
            bot_username=telegram.bot_username(),
            chats=[TelegramChatOut.model_validate(c) for c in reminders.telegram_chats(db, company.id)],
        ),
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
    email = (", ".join(data.emails) or "account owners") if data.email_enabled else "off"
    days = ", ".join(str(d) for d in data.days)
    log_action(db, user, "update", "company", company.id, f"Reminders {state} (email: {email}; {days} days before)")
    db.commit()
    return _status(db, company)


@router.post("/send-now", response_model=list[ReminderRunOut])
async def send_now(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Send everything pending right away on every connected channel (doesn't wait for the daily run)."""
    company = db.get(Company, user.company_id)
    if not reminders.active_channels(db, company):
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "No reminder channel is ready. Turn on email reminders or connect a Telegram chat.")
    runs = await run_in_threadpool(reminders.send_reminders, db, company, "manual")
    if runs and all(r.status == "failed" for r in runs):
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, " ".join(r.detail for r in runs))
    return runs


@router.post("/test", response_model=ReminderRunOut)
async def send_test(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Send a test email to the reminder recipients."""
    if not settings.smtp_configured:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Email isn't set up yet. Add the SMTP settings to backend/.env.")
    company = db.get(Company, user.company_id)
    run = await run_in_threadpool(reminders.send_test, db, company, "email")
    if run.status == "failed":
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, run.detail)
    return run


# ---------- Telegram ----------

def _need_telegram():
    if not telegram.configured():
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Telegram isn't set up yet. Add TELEGRAM_BOT_TOKEN to backend/.env.")


@router.post("/telegram/link", response_model=TelegramLinkOut)
async def telegram_link(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """A one-time link that connects a Telegram chat (private or group) to this company."""
    _need_telegram()
    name = await run_in_threadpool(telegram.bot_username)
    if not name:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Couldn't reach the Telegram bot. Check TELEGRAM_BOT_TOKEN.")
    code, expires = reminders.new_link_code(db, db.get(Company, user.company_id))
    return TelegramLinkOut(
        url=f"https://t.me/{name}?start={code}",
        group_url=f"https://t.me/{name}?startgroup={code}",
        expires_at=expires,
    )


@router.delete("/telegram/chats/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
def telegram_disconnect(chat_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    chat = db.get(TelegramChat, chat_id)
    if not chat or chat.company_id != user.company_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat not found")
    db.delete(chat)
    log_action(db, user, "delete", "company", user.company_id, f"Disconnected Telegram chat {chat.title}")
    db.commit()


@router.post("/telegram/test", response_model=ReminderRunOut)
async def telegram_test(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _need_telegram()
    company = db.get(Company, user.company_id)
    if not reminders.telegram_chats(db, company.id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Connect a Telegram chat first.")
    run = await run_in_threadpool(reminders.send_test, db, company, "telegram")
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
