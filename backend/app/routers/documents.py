import uuid
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit import log_action
from ..config import settings
from ..database import get_db
from ..models import Document, Driver, Truck, User
from ..schemas import DOC_TYPES, DocumentOut
from ..security import get_current_user

router = APIRouter(prefix="/api/documents", tags=["documents"])

ALLOWED_TYPES = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
}
UPLOAD_ROOT = Path(settings.upload_dir).resolve()


def _get_owned(db: Session, user: User, doc_id: int) -> Document:
    doc = db.get(Document, doc_id)
    if doc is None or doc.company_id != user.company_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return doc


def _parse_optional_int(value: str | None, field: str) -> int | None:
    if value is None or value.strip() == "":
        return None
    try:
        return int(value)
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"{field} must be a number")


@router.get("", response_model=list[DocumentOut])
def list_documents(
    driver_id: int | None = None,
    truck_id: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = select(Document).where(Document.company_id == user.company_id)
    if driver_id is not None:
        q = q.where(Document.driver_id == driver_id)
    if truck_id is not None:
        q = q.where(Document.truck_id == truck_id)
    return db.scalars(q.order_by(Document.uploaded_at.desc())).all()


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    doc_type: str = Form(...),
    title: str = Form(""),
    expiry_date: str | None = Form(None),
    driver_id: str | None = Form(None),
    truck_id: str | None = Form(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if doc_type not in DOC_TYPES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown document type")
    ext = ALLOWED_TYPES.get(file.content_type or "")
    if ext is None:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Only PDF, JPG and PNG files are allowed")

    expiry: date | None = None
    if expiry_date and expiry_date.strip():
        try:
            expiry = date.fromisoformat(expiry_date.strip())
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Expiry date must be YYYY-MM-DD")

    d_id = _parse_optional_int(driver_id, "driver_id")
    t_id = _parse_optional_int(truck_id, "truck_id")
    if d_id is not None:
        drv = db.get(Driver, d_id)
        if drv is None or drv.company_id != user.company_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Driver not found")
    if t_id is not None:
        trk = db.get(Truck, t_id)
        if trk is None or trk.company_id != user.company_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Truck not found")

    # Save the file under uploads/<company_id>/<random name>, reading in chunks to enforce the size limit.
    max_bytes = settings.max_upload_mb * 1024 * 1024
    folder = UPLOAD_ROOT / str(user.company_id)
    folder.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{ext}"
    target = folder / stored_name
    size = 0
    try:
        with target.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(
                        status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File is larger than {settings.max_upload_mb} MB"
                    )
                out.write(chunk)
    except HTTPException:
        target.unlink(missing_ok=True)
        raise

    original = Path(file.filename or "file").name[:255]
    doc = Document(
        company_id=user.company_id,
        driver_id=d_id,
        truck_id=t_id,
        doc_type=doc_type,
        title=(title.strip() or original)[:200],
        expiry_date=expiry,
        file_path=f"{user.company_id}/{stored_name}",
        original_filename=original,
        content_type=file.content_type or "application/octet-stream",
        size_bytes=size,
    )
    db.add(doc)
    db.flush()
    log_action(db, user, "upload", "document", doc.id, f"Uploaded {doc.title}")
    db.commit()
    return doc


@router.get("/{doc_id}/file")
def download_document(doc_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = _get_owned(db, user, doc_id)
    path = (UPLOAD_ROOT / doc.file_path).resolve()
    if not path.is_relative_to(UPLOAD_ROOT) or not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File is missing")
    return FileResponse(path, media_type=doc.content_type, filename=doc.original_filename)


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(doc_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = _get_owned(db, user, doc_id)
    path = (UPLOAD_ROOT / doc.file_path).resolve()
    log_action(db, user, "delete", "document", doc.id, f"Deleted {doc.title}")
    db.delete(doc)
    db.commit()
    if path.is_relative_to(UPLOAD_ROOT):
        path.unlink(missing_ok=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
