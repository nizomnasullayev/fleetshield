from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from ..audit import log_action
from ..config import settings
from ..database import get_db
from ..fleet_import import ImportFileError, read_file, save_rows
from ..models import User
from ..schemas import ImportCommitIn, ImportPreviewOut, ImportResultOut
from ..security import can_edit

router = APIRouter(prefix="/api/import", tags=["import"])


@router.post("/preview", response_model=ImportPreviewOut)
async def preview(
    file: UploadFile = File(...),
    name_order: Literal["auto", "first_last", "last_first"] = Form("auto"),  # auto: guessed per name
    user: User = Depends(can_edit),
    db: Session = Depends(get_db),
):
    """Read a driver & truck list and show what importing it would do. Nothing is saved."""
    max_bytes = settings.max_upload_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File is larger than {settings.max_upload_mb} MB")
    try:
        return await run_in_threadpool(
            read_file, db, user.company_id, data, file.filename or "", name_order
        )
    except ImportFileError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))


@router.post("", response_model=ImportResultOut)
def commit(data: ImportCommitIn, user: User = Depends(can_edit), db: Session = Depends(get_db)):
    """Save the rows the user kept from the preview. All or nothing."""
    counts = save_rows(db, user.company_id, data.rows)
    parts = [
        f"{counts['drivers_added']} drivers added", f"{counts['drivers_updated']} updated",
        f"{counts['trucks_added']} trucks added", f"{counts['trucks_updated']} updated",
    ]
    log_action(db, user, "import", "fleet", None, "Imported from a spreadsheet: " + ", ".join(parts))
    db.commit()
    return counts
