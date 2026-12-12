from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..audit import log_action
from ..cdl_scan import CdlReadError, scan_cdl
from ..cdl_states import STATES
from ..config import settings
from ..database import get_db
from ..models import Document, Driver, Truck, User
from ..schemas import CdlScanOut, DriverIn, DriverOut
from ..security import can_edit, get_current_user

router = APIRouter(prefix="/api/drivers", tags=["drivers"])

SCAN_TYPES = {"application/pdf", "image/jpeg", "image/png"}


@router.get("/cdl-states")
def cdl_states(_: User = Depends(get_current_user)):
    """States the CDL reader knows, for the state picker."""
    return [{"code": s.code, "name": s.name} for s in sorted(STATES.values(), key=lambda s: s.name)]


@router.post("/scan-cdl", response_model=CdlScanOut)
async def scan_cdl_upload(
    file: UploadFile = File(...),
    state: str | None = Form(None),
    _: User = Depends(can_edit),
):
    """Read driver details from a CDL photo/PDF. Nothing is saved."""
    state = (state or "").strip().upper() or None
    if state is not None and state not in STATES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown state")
    if file.content_type not in SCAN_TYPES:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Only PDF, JPG and PNG files are allowed")
    max_bytes = settings.max_upload_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File is larger than {settings.max_upload_mb} MB")
    try:
        # Image decoding is CPU work; keep it off the event loop.
        return await run_in_threadpool(scan_cdl, data, file.content_type, state)
    except CdlReadError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))


def _get_owned(db: Session, user: User, driver_id: int) -> Driver:
    driver = db.get(Driver, driver_id)
    if driver is None or driver.company_id != user.company_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Driver not found")
    return driver


def _checked(db: Session, user: User, data: DriverIn) -> dict:
    """The driver's fields, after checking the truck and tidying up a termination."""
    values = data.model_dump()
    if data.truck_id is not None:
        truck = db.get(Truck, data.truck_id)
        if truck is None or truck.company_id != user.company_id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown truck")
    if data.status == "terminated":
        values["truck_id"] = None  # the truck is free for the next driver
        values["termination_date"] = data.termination_date or date.today()
    else:
        values["termination_date"] = None
    return values


@router.get("", response_model=list[DriverOut])
def list_drivers(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = (
        select(Driver)
        .where(Driver.company_id == user.company_id)
        .order_by(Driver.last_name, Driver.first_name)
    )
    return db.scalars(q).all()


@router.post("", response_model=DriverOut, status_code=status.HTTP_201_CREATED)
def create_driver(data: DriverIn, user: User = Depends(can_edit), db: Session = Depends(get_db)):
    driver = Driver(company_id=user.company_id, **_checked(db, user, data))
    db.add(driver)
    db.flush()
    log_action(db, user, "create", "driver", driver.id, f"Added driver {driver.first_name} {driver.last_name}")
    db.commit()
    return driver


@router.put("/{driver_id}", response_model=DriverOut)
def update_driver(
    driver_id: int, data: DriverIn, user: User = Depends(can_edit), db: Session = Depends(get_db)
):
    driver = _get_owned(db, user, driver_id)
    for key, value in _checked(db, user, data).items():
        setattr(driver, key, value)
    log_action(db, user, "update", "driver", driver.id, f"Updated driver {driver.first_name} {driver.last_name}")
    db.commit()
    return driver


@router.delete("/{driver_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_driver(driver_id: int, user: User = Depends(can_edit), db: Session = Depends(get_db)):
    driver = _get_owned(db, user, driver_id)
    # Keep the driver's documents, just unlink them.
    db.execute(update(Document).where(Document.driver_id == driver.id).values(driver_id=None))
    log_action(db, user, "delete", "driver", driver.id, f"Removed driver {driver.first_name} {driver.last_name}")
    db.delete(driver)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
