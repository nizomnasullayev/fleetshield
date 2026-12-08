from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import User

ALGORITHM = "HS256"
_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


def create_access_token(user_id: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    return jwt.encode({"sub": str(user_id), "exp": expire}, settings.jwt_secret, algorithm=ALGORITHM)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if creds is None:
        raise unauthorized
    try:
        payload = jwt.decode(creds.credentials, settings.jwt_secret, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise unauthorized
    user = db.get(User, user_id)
    if user is None:
        raise unauthorized
    return user


# ---------- Roles ----------
# owner:  everything, and can't be removed. One per company (the person who signed up).
# admin:  everything except changing the owner: team, company profile, reminder settings.
# editor: add, edit and delete drivers, trucks and documents.
# viewer: read only.
ROLES = ("owner", "admin", "editor", "viewer")
_RANK = {role: i for i, role in enumerate(reversed(ROLES))}  # viewer 0 ... owner 3


def has_role(user: User, role: str) -> bool:
    return _RANK.get(user.role, 0) >= _RANK[role]


def require_role(role: str):
    """Dependency: the signed-in user, if they have at least this role (403 otherwise)."""

    def check(user: User = Depends(get_current_user)) -> User:
        if not has_role(user, role):
            need = {"admin": "an admin", "editor": "an editor or admin", "owner": "the owner"}.get(role, role)
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Only {need} can do this. Ask your account owner.")
        return user

    return check


can_edit = require_role("editor")
is_admin = require_role("admin")
