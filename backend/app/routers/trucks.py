from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from ..audit import log_action
from ..config import settings
from ..database import get_db
from ..models import Document, Driver, Truck, TruckPermit, User
from ..schemas import PermitIn, RegistrationScanOut, TruckIn, TruckOut
from ..security import can_edit, get_current_user
from ..vehicle_scan import RegistrationReadError, scan_registration

router = APIRouter(prefix="/api/trucks", tags=["trucks"])

SCAN_TYPES = {"application/pdf", "image/jpeg", "image/png"}


@router.post("/scan-registration", response_model=RegistrationScanOut)
async def scan_registration_upload(file: UploadFile = File(...), _: User = Depends(can_edit)):
    """Read truck details from a registration or IRP cab card (photo/PDF). Nothing is saved."""
    if file.content_type not in SCAN_TYPES:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Only PDF, JPG and PNG files are allowed")
    max_bytes = settings.max_upload_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File is larger than {settings.max_upload_mb} MB")
    try:
        return await run_in_threadpool(scan_registration, data, file.content_type)
    except RegistrationReadError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))


def _get_owned(db: Session, user: User, truck_id: int) -> Truck:
    truck = db.get(Truck, truck_id)
    if truck is None or truck.company_id != user.company_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Truck not found")
    return truck


def set_permits(truck: Truck, permits: list[PermitIn]) -> None:
    """Make the truck's permits exactly `permits`, keeping rows that are still there."""
    wanted = {p.kind: p for p in permits}
    for row in list(truck.permits):
        if row.kind not in wanted:
            truck.permits.remove(row)
    have = {row.kind: row for row in truck.permits}
    for kind, p in wanted.items():
        row = have.get(kind)
        if row is None:
            truck.permits.append(TruckPermit(kind=kind, number=p.number, expiry=p.expiry))
        else:
            row.number, row.expiry = p.number, p.expiry


@router.get("", response_model=list[TruckOut])
def list_trucks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = (
        select(Truck)
        .where(Truck.company_id == user.company_id)
        .options(selectinload(Truck.permits))
        .order_by(Truck.unit_number)
    )
    return db.scalars(q).all()


@router.post("", response_model=TruckOut, status_code=status.HTTP_201_CREATED)
def create_truck(data: TruckIn, user: User = Depends(can_edit), db: Session = Depends(get_db)):
    truck = Truck(company_id=user.company_id, **data.model_dump(exclude={"permits"}))
    set_permits(truck, data.permits)
    db.add(truck)
    db.flush()
    log_action(db, user, "create", "truck", truck.id, f"Added truck #{truck.unit_number}")
    db.commit()
    return truck


@router.put("/{truck_id}", response_model=TruckOut)
def update_truck(
    truck_id: int, data: TruckIn, user: User = Depends(can_edit), db: Session = Depends(get_db)
):
    truck = _get_owned(db, user, truck_id)
    for key, value in data.model_dump(exclude={"permits"}).items():
        setattr(truck, key, value)
    set_permits(truck, data.permits)
    log_action(db, user, "update", "truck", truck.id, f"Updated truck #{truck.unit_number}")
    db.commit()
    return truck


@router.delete("/{truck_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_truck(truck_id: int, user: User = Depends(can_edit), db: Session = Depends(get_db)):
    truck = _get_owned(db, user, truck_id)
    db.execute(update(Document).where(Document.truck_id == truck.id).values(truck_id=None))
    db.execute(update(Driver).where(Driver.truck_id == truck.id).values(truck_id=None))
    log_action(db, user, "delete", "truck", truck.id, f"Removed truck #{truck.unit_number}")
    db.delete(truck)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
