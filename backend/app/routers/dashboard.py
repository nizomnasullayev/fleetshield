from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..alerts import collect_alerts
from ..config import settings
from ..database import get_db
from ..models import AuditLog, Document, Driver, Truck, User
from ..schemas import AuditOut, DashboardOut
from ..security import get_current_user

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cid = user.company_id
    found = collect_alerts(db, cid, settings.alert_window_days)
    drivers = db.scalar(
        select(func.count()).select_from(Driver).where(Driver.company_id == cid, Driver.status == "active")
    ) or 0
    trucks = db.scalar(
        select(func.count()).select_from(Truck).where(Truck.company_id == cid, Truck.status == "active")
    ) or 0
    doc_count = db.scalar(select(func.count()).select_from(Document).where(Document.company_id == cid)) or 0

    return DashboardOut(
        drivers=drivers,
        trucks=trucks,
        documents=doc_count,
        expired=sum(1 for a in found if a.status == "expired"),
        due_soon=sum(1 for a in found if a.status == "due_soon"),
        window_days=settings.alert_window_days,
        alerts=found,
    )


@router.get("/activity", response_model=list[AuditOut])
def activity(limit: int = 100, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    limit = max(1, min(limit, 500))
    q = (
        select(AuditLog)
        .where(AuditLog.company_id == user.company_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
    )
    return db.scalars(q).all()
