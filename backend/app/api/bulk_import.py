from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.auth.service import require_roles
from app.core.config import settings
from app.deps import get_db
from app.models.user import User, UserRole
from app.schemas.bulk_import import BulkImportResult
from app.services.audit import log_action
from app.services.bulk_import import generate_template, import_items, parse_rows_from_workbook

router = APIRouter(prefix="/items/bulk-import", tags=["catalog"])

_write_roles = require_roles(UserRole.admin, UserRole.librarian)

_XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/template", dependencies=[Depends(_write_roles)])
def download_template() -> StreamingResponse:
    buffer = generate_template()
    return StreamingResponse(
        buffer,
        media_type=_XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": 'attachment; filename="mau-nhap-lieu.xlsx"'},
    )


@router.post("", response_model=BulkImportResult, status_code=status.HTTP_201_CREATED)
def upload_bulk_import(
    file: UploadFile,
    db: Session = Depends(get_db),
    current_user: User = Depends(_write_roles),
) -> BulkImportResult:
    rows = parse_rows_from_workbook(file.file)
    if len(rows) > settings.MAX_BULK_IMPORT_ROWS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"File có {len(rows)} dòng, vượt giới hạn "
                f"{settings.MAX_BULK_IMPORT_ROWS} dòng/lần nhập"
            ),
        )
    result = import_items(db, rows)
    # import_items() tự commit() bên trong nên log ở đây nằm trong 1
    # transaction riêng, giống create_user ở admin_users.py.
    log_action(
        db, current_user, "item.bulk_import",
        detail=f"tạo {result.created} dòng, lỗi {result.failed} dòng",
    )
    db.commit()
    return result
