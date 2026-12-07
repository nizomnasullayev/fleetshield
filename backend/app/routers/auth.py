from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit import log_action
from ..database import get_db
from ..models import Company, User
from ..schemas import LoginIn, MeOut, RegisterIn, TokenOut
from ..security import create_access_token, get_current_user, hash_password, verify_password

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
    company = db.get(Company, user.company_id)
    return TokenOut(access_token=create_access_token(user.id), user=user, company=company)


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return MeOut(user=user, company=db.get(Company, user.company_id))
