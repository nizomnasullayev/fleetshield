from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..audit import log_action
from ..database import get_db
from ..models import Document, Truck, User
from ..schemas import TruckIn, TruckOut
from ..security import get_current_user

router = APIRouter(prefix="/api/trucks", tags=["trucks"])


def _get_owned(db: Session, user: User, truck_id: int) -> Truck:
    truck = db.get(Truck, truck_id)
    if truck is None or truck.company_id != user.company_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Truck not found")
    return truck


@router.get("", response_model=list[TruckOut])
def list_trucks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(Truck).where(Truck.company_id == user.company_id).order_by(Truck.unit_number)
    return db.scalars(q).all()


@router.post("", response_model=TruckOut, status_code=status.HTTP_201_CREATED)
def create_truck(data: TruckIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    truck = Truck(company_id=user.company_id, **data.model_dump())
    db.add(truck)
    db.flush()
    log_action(db, user, "create", "truck", truck.id, f"Added truck #{truck.unit_number}")
    db.commit()
    return truck


@router.put("/{truck_id}", response_model=TruckOut)
def update_truck(
    truck_id: int, data: TruckIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    truck = _get_owned(db, user, truck_id)
    for key, value in data.model_dump().items():
        setattr(truck, key, value)
    log_action(db, user, "update", "truck", truck.id, f"Updated truck #{truck.unit_number}")
    db.commit()
    return truck


@router.delete("/{truck_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_truck(truck_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    truck = _get_owned(db, user, truck_id)
    db.execute(update(Document).where(Document.truck_id == truck.id).values(truck_id=None))
    log_action(db, user, "delete", "truck", truck.id, f"Removed truck #{truck.unit_number}")
    db.delete(truck)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
