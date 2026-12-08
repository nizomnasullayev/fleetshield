"""Team members: invite people by email or link, change their role, remove them."""

import hashlib
import html
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..audit import log_action
from ..config import settings
from ..database import get_db
from ..mailer import EmailError, send_email
from ..models import Company, Invite, User
from ..schemas import InviteCreatedOut, InviteIn, InviteOut, MemberOut, RoleIn, TeamOut
from ..security import get_current_user, has_role, is_admin

router = APIRouter(prefix="/api/team", tags=["team"])

INVITE_DAYS = 7
ROLE_LABEL = {"owner": "Owner", "admin": "Admin", "editor": "Editor", "viewer": "Viewer"}


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def find_invite(db: Session, token: str) -> Invite | None:
    """A pending, unexpired invite for this link token."""
    invite = db.scalar(select(Invite).where(Invite.token_hash == hash_token(token)))
    if not invite:
        return None
    expires = invite.expires_at if invite.expires_at.tzinfo else invite.expires_at.replace(tzinfo=timezone.utc)
    return invite if expires > datetime.now(timezone.utc) else None


def _team(db: Session, user: User) -> TeamOut:
    members = db.scalars(select(User).where(User.company_id == user.company_id).order_by(User.id)).all()
    invites = []
    if has_role(user, "admin"):
        invites = db.scalars(
            select(Invite).where(Invite.company_id == user.company_id).order_by(Invite.created_at.desc())
        ).all()
    return TeamOut(
        members=[MemberOut.model_validate(m) for m in members],
        invites=[InviteOut.model_validate(i) for i in invites],
        email_configured=settings.smtp_configured,
    )


@router.get("", response_model=TeamOut)
def get_team(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _team(db, user)


def _invite_email(company: Company, inviter: str, role: str, link: str) -> tuple[str, str, str]:
    subject = f"{inviter} invited you to {company.name} on FleetShield"
    text = (f"{inviter} invited you to join {company.name} on FleetShield as {ROLE_LABEL[role]}.\n\n"
            f"Accept the invite: {link}\n\nThe link works for {INVITE_DAYS} days. "
            "If you didn't expect this, you can ignore this email.")
    body = f"""<!DOCTYPE html><html><body style="margin:0;background:#f4f6f8;padding:24px 12px">
<table role="presentation" width="100%" style="max-width:560px;margin:0 auto;background:#fff;border-top:4px solid #20b26b">
<tr><td style="padding:24px 28px">
<div style="font:800 20px Arial,sans-serif;color:#17222b">Fleet<span style="color:#20b26b">Shield</span></div>
<p style="font:15px Arial,sans-serif;color:#4b5761;margin:16px 0">
<b style="color:#1f2b35">{html.escape(inviter)}</b> invited you to join
<b style="color:#1f2b35">{html.escape(company.name)}</b> on FleetShield as <b>{ROLE_LABEL[role]}</b>.</p>
<p style="margin:22px 0"><a href="{html.escape(link)}" style="display:inline-block;padding:12px 22px;background:#20b26b;
color:#fff;font:700 13px Arial,sans-serif;letter-spacing:.06em;text-transform:uppercase;text-decoration:none">
Accept invite</a></p>
<p style="font:12px Arial,sans-serif;color:#8a959e;margin:0">The link works for {INVITE_DAYS} days.
If you didn't expect this, you can ignore this email.</p>
</td></tr></table></body></html>"""
    return subject, text, body


async def _issue(db: Session, user: User, invite: Invite) -> InviteCreatedOut:
    """Give the invite a fresh token and expiry, then email it if email is set up."""
    token = secrets.token_urlsafe(24)
    invite.token_hash = hash_token(token)
    invite.expires_at = datetime.now(timezone.utc) + timedelta(days=INVITE_DAYS)
    invite.invited_by_id, invite.invited_by_name = user.id, user.full_name
    db.commit()
    db.refresh(invite)
    link = f"{settings.app_url.rstrip('/')}/invite/{token}"
    emailed, error = False, None
    if settings.smtp_configured:
        company = db.get(Company, user.company_id)
        try:
            await run_in_threadpool(send_email, [invite.email], *_invite_email(company, user.full_name, invite.role, link))
            emailed = True
        except EmailError as exc:
            error = str(exc)
    return InviteCreatedOut(invite=InviteOut.model_validate(invite), link=link, emailed=emailed, email_error=error)


@router.post("/invites", response_model=InviteCreatedOut, status_code=status.HTTP_201_CREATED)
async def create_invite(data: InviteIn, user: User = Depends(is_admin), db: Session = Depends(get_db)):
    existing = db.scalar(select(User).where(User.email == data.email))
    if existing:
        where = "your team" if existing.company_id == user.company_id else "another company"
        raise HTTPException(status.HTTP_409_CONFLICT, f"{data.email} already has a FleetShield account ({where}).")
    # A new invite to the same address replaces the old one.
    db.execute(delete(Invite).where(Invite.company_id == user.company_id, Invite.email == data.email))
    invite = Invite(company_id=user.company_id, email=data.email, role=data.role)
    db.add(invite)
    log_action(db, user, "create", "company", user.company_id, f"Invited {data.email} as {ROLE_LABEL[data.role]}")
    return await _issue(db, user, invite)


@router.post("/invites/{invite_id}/resend", response_model=InviteCreatedOut)
async def resend_invite(invite_id: int, user: User = Depends(is_admin), db: Session = Depends(get_db)):
    invite = db.get(Invite, invite_id)
    if not invite or invite.company_id != user.company_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invite not found")
    return await _issue(db, user, invite)  # the old link stops working


@router.delete("/invites/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_invite(invite_id: int, user: User = Depends(is_admin), db: Session = Depends(get_db)):
    invite = db.get(Invite, invite_id)
    if not invite or invite.company_id != user.company_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invite not found")
    db.delete(invite)
    log_action(db, user, "delete", "company", user.company_id, f"Canceled the invite for {invite.email}")
    db.commit()


def _member(db: Session, user: User, member_id: int, verb: str) -> User:
    member = db.get(User, member_id)
    if not member or member.company_id != user.company_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Team member not found")
    if member.role == "owner":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"The account owner can't be {verb}.")
    if member.id == user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"You can't {'change your own role' if verb == 'changed' else 'remove yourself'}. "
                            "Ask another admin or the owner.")
    return member


@router.patch("/members/{member_id}", response_model=MemberOut)
def change_role(member_id: int, data: RoleIn, user: User = Depends(is_admin), db: Session = Depends(get_db)):
    member = _member(db, user, member_id, "changed")
    if member.role != data.role:
        log_action(db, user, "update", "company", user.company_id,
                   f"{member.full_name}: role {ROLE_LABEL[member.role]} → {ROLE_LABEL[data.role]}")
        member.role = data.role
        db.commit()
    return member


@router.delete("/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(member_id: int, user: User = Depends(is_admin), db: Session = Depends(get_db)):
    member = _member(db, user, member_id, "removed")
    # Their account is deleted, so they're signed out on their next request. The activity log keeps their name.
    log_action(db, user, "delete", "company", user.company_id, f"Removed {member.full_name} ({member.email}) from the team")
    db.delete(member)
    db.commit()
