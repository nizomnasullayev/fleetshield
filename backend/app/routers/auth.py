from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit import log_action
from ..database import get_db
from ..models import Company, User
from ..schemas import AcceptInviteIn, InviteInfoOut, LoginIn, MeOut, RegisterIn, TokenOut
from ..security import create_access_token, get_current_user, hash_password, verify_password
from .team import ROLE_LABEL, find_invite

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(data: RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == data.email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")

    company = Company(name=data.company_name.strip(), dot_number=data.dot_number, mc_number=data.mc_number)
    db.add(company)
    db.flush()
    user = User(
        company_id=company.id,
        email=data.email,
        full_name=data.full_name.strip(),
        password_hash=hash_password(data.password),
        role="owner",
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()
    log_action(db, user, "create", "company", company.id, f"Account created for {company.name}")
    db.commit()
    return TokenOut(access_token=create_access_token(user.id), user=user, company=company)


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email))
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    company = db.get(Company, user.company_id)
    return TokenOut(access_token=create_access_token(user.id), user=user, company=company)


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return MeOut(user=user, company=db.get(Company, user.company_id))


# ---------- Invites (public: the person accepting has no account yet) ----------

_BAD_INVITE = "This invite link is invalid or has expired. Ask your team admin for a new one."


@router.get("/invite/{token}", response_model=InviteInfoOut)
def invite_info(token: str, db: Session = Depends(get_db)):
    invite = find_invite(db, token)
    if not invite:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _BAD_INVITE)
    company = db.get(Company, invite.company_id)
    return InviteInfoOut(company_name=company.name, email=invite.email, role=invite.role,
                         invited_by_name=invite.invited_by_name)


@router.post("/accept-invite", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def accept_invite(data: AcceptInviteIn, db: Session = Depends(get_db)):
    invite = find_invite(db, data.token)
    if not invite:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _BAD_INVITE)
    if db.scalar(select(User).where(User.email == invite.email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists. Sign in instead.")
    user = User(
        company_id=invite.company_id,
        email=invite.email,
        full_name=data.full_name.strip(),
        password_hash=hash_password(data.password),
        role=invite.role,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.delete(invite)
    db.flush()
    log_action(db, user, "create", "company", invite.company_id,
               f"{user.full_name} joined the team as {ROLE_LABEL[invite.role]}")
    db.commit()
    return TokenOut(access_token=create_access_token(user.id), user=user, company=db.get(Company, user.company_id))
