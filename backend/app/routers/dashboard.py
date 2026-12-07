from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import AuditLog, Document, Driver, Truck, User
from ..schemas import Alert, AuditOut, DashboardOut
from ..security import get_current_user

router = APIRouter(prefix="/api", tags=["dashboard"])

DOC_LABELS = {
    "cdl": "CDL",
    "medical_card": "Medical card",
    "mvr": "MVR",
    "drug_test": "Drug test",
    "application": "Application",
    "registration": "Registration",
    "insurance": "Insurance",
    "inspection": "Inspection",
    "permit": "Permit",
    "lease": "Lease",
    "other": "Document",
}


def _alert(kind, entity_id, name, item, due: date | None, today: date, horizon: date) -> Alert | None:
    if due is None or due > horizon:
        return None
    days_left = (due - today).days
    return Alert(
        kind=kind,
        entity_id=entity_id,
        name=name,
        item=item,
        due_date=due,
        days_left=days_left,
        status="expired" if days_left < 0 else "due_soon",
    )


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cid = user.company_id
    today = date.today()
    horizon = today + timedelta(days=settings.alert_window_days)
    alerts: list[Alert] = []

    drivers = db.scalars(select(Driver).where(Driver.company_id == cid, Driver.status == "active")).all()
    for d in drivers:
        name = f"{d.first_name} {d.last_name}"
        alerts.append(_alert("driver", d.id, name, "CDL", d.cdl_expiry, today, horizon))
        alerts.append(_alert("driver", d.id, name, "Medical card", d.medical_card_expiry, today, horizon))

    trucks = db.scalars(select(Truck).where(Truck.company_id == cid, Truck.status == "active")).all()
    for t in trucks:
        name = f"Truck #{t.unit_number}"
        alerts.append(_alert("truck", t.id, name, "Registration", t.registration_expiry, today, horizon))
        alerts.append(_alert("truck", t.id, name, "Annual inspection", t.annual_inspection_due, today, horizon))
        alerts.append(_alert("truck", t.id, name, "Insurance", t.insurance_expiry, today, horizon))

    docs = db.scalars(
        select(Document).where(Document.company_id == cid, Document.expiry_date.is_not(None))
    ).all()
    for doc in docs:
        alerts.append(
            _alert("document", doc.id, doc.title, DOC_LABELS.get(doc.doc_type, "Document"), doc.expiry_date, today, horizon)
        )

    found = sorted((a for a in alerts if a is not None), key=lambda a: a.due_date)
    doc_count = db.scalar(select(func.count()).select_from(Document).where(Document.company_id == cid)) or 0

    return DashboardOut(
        drivers=len(drivers),
        trucks=len(trucks),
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
