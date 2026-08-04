from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.service import require_roles
from app.core.config import settings
from app.deps import get_db
from app.models.user import UserRole
from app.schemas.metadata_extraction import ExtractedMetadataOut
from app.services.metadata_extraction import MetadataExtractionError, extract_item_metadata

router = APIRouter(prefix="/items", tags=["catalog"])

_write_roles = require_roles(UserRole.admin, UserRole.librarian)


@router.post("/extract-metadata", response_model=ExtractedMetadataOut)
def extract_metadata(
    file: UploadFile, db: Session = Depends(get_db), current_user=Depends(_write_roles)
) -> ExtractedMetadataOut:
    data = file.file.read()
    max_bytes = settings.MAX_PDF_EXTRACT_SIZE_MB * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File vượt quá {settings.MAX_PDF_EXTRACT_SIZE_MB}MB",
        )

    try:
        result = extract_item_metadata(db, data, actor=current_user)
    except MetadataExtractionError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    # Nhánh DOI có thể đã tự tạo Author mới (xem match_or_create_authors) —
    # commit ngay để không mất khi request kết thúc; các nhánh khác không
    # đổi gì nên commit() ở đây vô hại (no-op).
    db.commit()

    return ExtractedMetadataOut(
        title=result.title,
        isbn=result.isbn,
        doi=result.doi,
        publisher=result.publisher,
        published_year=result.published_year,
        abstract=result.abstract,
        matched_author_ids=result.matched_author_ids,
        suggested_author_names=result.suggested_author_names,
        created_author_names=result.created_author_names,
        source=result.source,
    )
