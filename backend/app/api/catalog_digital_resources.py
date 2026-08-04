import hashlib
import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.service import get_current_user, require_roles
from app.core.config import settings
from app.core.errors import NotFoundError
from app.deps import get_db
from app.models.catalog import DigitalResource, Item
from app.models.user import User, UserRole
from app.schemas.catalog import DigitalResourceOut
from app.services import storage
from app.services.audit import log_action

router = APIRouter(tags=["catalog"])

_write_roles = require_roles(UserRole.admin, UserRole.librarian)


def _get_item_or_404(db: Session, item_id: int) -> Item:
    item = db.get(Item, item_id)
    if item is None:
        raise NotFoundError("Item not found")
    return item


def _get_resource_or_404(db: Session, resource_id: int) -> DigitalResource:
    resource = db.get(DigitalResource, resource_id)
    if resource is None:
        raise NotFoundError("Digital resource not found")
    return resource


@router.post(
    "/items/{item_id}/digital-resources", response_model=DigitalResourceOut, status_code=201
)
def upload_digital_resource(
    item_id: int,
    file: UploadFile,
    db: Session = Depends(get_db),
    current_user: User = Depends(_write_roles),
) -> DigitalResource:
    _get_item_or_404(db, item_id)

    file.file.seek(0, 2)
    size_bytes = file.file.tell()
    file.file.seek(0)

    hasher = hashlib.sha256()
    for chunk in iter(lambda: file.file.read(1024 * 1024), b""):
        hasher.update(chunk)
    checksum_sha256 = hasher.hexdigest()
    file.file.seek(0)

    object_key = f"items/{item_id}/{uuid.uuid4()}-{file.filename}"
    storage.put_object(
        object_key,
        file.file,
        length=size_bytes,
        content_type=file.content_type or "application/octet-stream",
    )

    resource = DigitalResource(
        item_id=item_id,
        object_key=object_key,
        file_name=file.filename or "unnamed",
        mime_type=file.content_type or "application/octet-stream",
        size_bytes=size_bytes,
        checksum_sha256=checksum_sha256,
        uploaded_by_user_id=current_user.id,
    )
    db.add(resource)
    db.flush()
    log_action(
        db, current_user, "digital_resource.upload", target_type="digital_resource",
        target_id=resource.id, detail=resource.file_name,
    )
    db.commit()
    db.refresh(resource)
    return resource


@router.get("/items/{item_id}/digital-resources", response_model=list[DigitalResourceOut])
def list_digital_resources(
    item_id: int, db: Session = Depends(get_db), _current=Depends(get_current_user)
) -> list[DigitalResource]:
    _get_item_or_404(db, item_id)
    return list(
        db.execute(
            select(DigitalResource)
            .where(DigitalResource.item_id == item_id)
            .order_by(DigitalResource.id)
        ).scalars()
    )


@router.get("/digital-resources/{resource_id}/download")
def download_digital_resource(
    resource_id: int, db: Session = Depends(get_db), _current=Depends(get_current_user)
) -> Response:
    # Auth vẫn xử lý đầy đủ ở đây (Depends(get_current_user)) — response không
    # trả bytes file, chỉ trả lệnh cho nginx (edge) tự lấy file từ MinIO (có
    # cache) và trả về client, tránh backend phải truyền tải bytes lẫn tránh
    # phải phát presigned URL độc lập với vòng đời xác thực của request.
    resource = _get_resource_or_404(db, resource_id)
    encoded_key = quote(resource.object_key, safe="/")
    return Response(
        status_code=200,
        headers={
            "X-Accel-Redirect": f"/_minio-internal/{settings.MINIO_BUCKET}/{encoded_key}",
            "Content-Disposition": f'attachment; filename="{resource.file_name}"',
            "Content-Type": resource.mime_type,
        },
    )


@router.delete("/digital-resources/{resource_id}", status_code=204)
def delete_digital_resource(
    resource_id: int, db: Session = Depends(get_db), current_user: User = Depends(_write_roles)
) -> None:
    resource = _get_resource_or_404(db, resource_id)
    storage.delete_object(resource.object_key)
    log_action(
        db, current_user, "digital_resource.delete", target_type="digital_resource",
        target_id=resource.id, detail=resource.file_name,
    )
    db.delete(resource)
    db.commit()
