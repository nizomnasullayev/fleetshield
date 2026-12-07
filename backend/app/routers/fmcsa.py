import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import fmcsa
from ..config import settings
from ..database import get_db
from ..models import Company, FmcsaCache, Truck, User
from ..security import get_current_user

router = APIRouter(prefix="/api/fmcsa", tags=["fmcsa"])

# A forced refresh within this time just returns the copy we already have.
MIN_REFRESH = timedelta(minutes=5)


def clean_dot(raw: str) -> str:
    dot = re.sub(r"\D", "", raw or "").lstrip("0")
    if not dot or len(dot) > 8:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Enter a USDOT number (up to 8 digits)")
    return dot


def _aware(dt: datetime) -> datetime:
    # SQLite gives back naive datetimes; PostgreSQL keeps the time zone.
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


@router.get("/carrier/{dot}")
def carrier(dot: str, refresh: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    dot = clean_dot(dot)
    now = datetime.now(timezone.utc)
    cached = db.get(FmcsaCache, dot)
    age = now - _aware(cached.fetched_at) if cached else None

    warning = None
    fresh_enough = age is not None and age < timedelta(hours=settings.fmcsa_cache_hours)
    if cached is None or (refresh and age >= MIN_REFRESH) or (not refresh and not fresh_enough):
        try:
            data = fmcsa.lookup(dot)
        except fmcsa.CarrierNotFound:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"No carrier found with USDOT {dot}")
        except fmcsa.FmcsaError as e:
            if cached is None:
                raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"{e}. Please try again in a minute.")
            data = cached.data
            warning = f"{e}, so this is the copy saved on {_aware(cached.fetched_at):%b %d, %Y %H:%M} UTC."
        else:
            if cached is None:
                cached = FmcsaCache(dot_number=dot, data=data, fetched_at=now)
                db.add(cached)
            else:
                cached.data, cached.fetched_at = data, now
            db.commit()
    else:
        data = cached.data

    company = db.get(Company, user.company_id)
    return {
        **data,
        "is_mine": bool(company and company.dot_number and company.dot_number.lstrip("0") == dot),
        "truck_matches": _truck_matches(db, user.company_id, data.get("recent", [])),
        "warning": warning,
    }


def _truck_matches(db: Session, company_id: int, inspections: list[dict]) -> dict[str, str]:
    """Inspection id -> "Truck #12" when the inspected VIN is one of this company's trucks."""
    vins = {i["vin"].upper() for i in inspections if i.get("vin")}
    if not vins:
        return {}
    rows = db.execute(
        select(Truck.vin, Truck.unit_number).where(Truck.company_id == company_id, func.upper(Truck.vin).in_(vins))
    ).all()
    by_vin = {vin.upper(): unit for vin, unit in rows}
    return {i["id"]: f"Truck #{by_vin[i['vin'].upper()]}" for i in inspections if i.get("vin") and i["vin"].upper() in by_vin}
