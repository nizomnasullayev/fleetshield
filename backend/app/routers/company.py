from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..audit import log_action
from ..database import get_db
from ..models import Company, User
from ..schemas import CompanyIn, CompanyOut
from ..security import get_current_user

router = APIRouter(prefix="/api/company", tags=["company"])


@router.put("", response_model=CompanyOut)
def update_company(data: CompanyIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    company = db.get(Company, user.company_id)
    changes = []
    for field in ("name", "dot_number", "mc_number"):
        new = getattr(data, field)
        if field == "name":
            new = new.strip()
        if getattr(company, field) != new:
            changes.append(f"{field.replace('_', ' ')}: {getattr(company, field) or '-'} → {new or '-'}")
            setattr(company, field, new)
    if changes:
        log_action(db, user, "update", "company", company.id, "Company details changed (" + "; ".join(changes) + ")")
        db.commit()
    return company
