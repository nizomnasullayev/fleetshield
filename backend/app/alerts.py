"""Expiring and expired items for a company. Used by the dashboard and the email reminders."""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .models import Document, Driver, Truck
from .schemas import PERMIT_LABELS, Alert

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


def a_year_after(day: date | None) -> date | None:
    """The same date next year (Feb 29 becomes Feb 28)."""
    if day is None:
        return None
    try:
        return day.replace(year=day.year + 1)
    except ValueError:
        return day.replace(year=day.year + 1, day=28)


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


def collect_alerts(db: Session, company_id: int, within_days: int, today: date | None = None) -> list[Alert]:
    """Everything expired or expiring within `within_days`, soonest first. Inactive drivers
    and trucks are left out."""
    today = today or date.today()
    horizon = today + timedelta(days=within_days)
    alerts: list[Alert | None] = []

    drivers = db.scalars(select(Driver).where(Driver.company_id == company_id, Driver.status == "active")).all()
    for d in drivers:
        name = f"{d.first_name} {d.last_name}"
        alerts.append(_alert("driver", d.id, name, "CDL", d.cdl_expiry, today, horizon))
        alerts.append(_alert("driver", d.id, name, "Medical card", d.medical_card_expiry, today, horizon))
        # FMCSA wants both done at least once a year.
        alerts.append(_alert("driver", d.id, name, "Clearinghouse query", a_year_after(d.clearinghouse_date), today, horizon))
        alerts.append(_alert("driver", d.id, name, "Annual MVR", a_year_after(d.mvr_date), today, horizon))

    trucks = db.scalars(
        select(Truck)
        .where(Truck.company_id == company_id, Truck.status == "active")
        .options(selectinload(Truck.permits))
    ).all()
    for t in trucks:
        name = f"Truck #{t.unit_number}"
        alerts.append(_alert("truck", t.id, name, "Registration", t.registration_expiry, today, horizon))
        alerts.append(_alert("truck", t.id, name, "Annual inspection", t.annual_inspection_due, today, horizon))
        alerts.append(_alert("truck", t.id, name, "Insurance", t.insurance_expiry, today, horizon))
        for p in t.permits:
            alerts.append(_alert("truck", t.id, name, PERMIT_LABELS.get(p.kind, p.kind), p.expiry, today, horizon))

    docs = db.scalars(
        select(Document).where(Document.company_id == company_id, Document.expiry_date.is_not(None))
    ).all()
    for doc in docs:
        label = DOC_LABELS.get(doc.doc_type, "Document")
        alerts.append(_alert("document", doc.id, doc.title, label, doc.expiry_date, today, horizon))

    return sorted((a for a in alerts if a is not None), key=lambda a: (a.due_date, a.name))
