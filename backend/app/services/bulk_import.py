from io import BytesIO
from typing import BinaryIO
from uuid import uuid4

from openpyxl import Workbook, load_workbook
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.catalog import Author, Category, Copy, Item, ItemAuthor, ItemCategory, ItemType
from app.schemas.bulk_import import BulkImportResult, BulkImportRowError
from app.services.text_normalize import normalize_vi

HEADERS = [
    "loai",
    "tieu_de",
    "phu_de",
    "isbn",
    "doi",
    "nha_xuat_ban",
    "nam_xuat_ban",
    "ngon_ngu",
    "tom_tat",
    "tac_gia",
    "danh_muc",
    "so_ban_sao",
    "ma_vach",
]

_SAMPLE_ROW = [
    "book",
    "Nhập môn Cơ sở dữ liệu",
    "",
    "978-604-1-00000-0",
    "",
    "NXB Đại học Quốc gia",
    2024,
    "vi",
    "Giáo trình nhập môn cơ sở dữ liệu quan hệ.",
    "Nguyễn Văn A; Trần Thị B",
    "Công nghệ thông tin",
    3,
    "",
]


class RowValidationError(Exception):
    pass


def generate_template() -> BytesIO:
    wb = Workbook()
    ws = wb.active
    ws.title = "items"
    ws.append(HEADERS)
    ws.append(_SAMPLE_ROW)
    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def parse_rows_from_workbook(file: BinaryIO) -> list[dict]:
    wb = load_workbook(file, read_only=True, data_only=True)
    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    try:
        header = [str(h).strip() if h is not None else "" for h in next(rows_iter)]
    except StopIteration:
        return []

    rows = []
    for values in rows_iter:
        if all(v is None for v in values):
            continue
        rows.append(dict(zip(header, values)))
    return rows


def _get(row: dict, key: str) -> str | None:
    val = row.get(key)
    if val is None:
        return None
    val = str(val).strip()
    return val or None


def _split_names(val: str | None) -> list[str]:
    if not val:
        return []
    return [p.strip() for p in val.split(";") if p.strip()]


def _get_or_create_author(db: Session, name: str) -> Author:
    normalized = normalize_vi(name)
    existing = db.execute(
        select(Author).where(Author.name_normalized == normalized)
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    author = Author(full_name=name, name_normalized=normalized)
    db.add(author)
    db.flush()
    return author


def _get_or_create_category(db: Session, name: str) -> Category:
    existing = db.execute(select(Category).where(Category.name == name)).scalar_one_or_none()
    if existing is not None:
        return existing
    category = Category(name=name)
    db.add(category)
    db.flush()
    return category


def _parse_int(val: str | None, field_name: str) -> int | None:
    if val is None:
        return None
    try:
        return int(float(val))
    except ValueError as exc:
        raise RowValidationError(f"'{field_name}' không hợp lệ: {val!r}") from exc


def _create_item_from_row(db: Session, row: dict) -> Item:
    loai = _get(row, "loai")
    if loai not in {t.value for t in ItemType}:
        raise RowValidationError(f"Cột 'loai' phải là book/thesis/paper, nhận được: {loai!r}")

    title = _get(row, "tieu_de")
    if not title:
        raise RowValidationError("Thiếu 'tieu_de'")

    published_year = _parse_int(_get(row, "nam_xuat_ban"), "nam_xuat_ban")

    item = Item(
        type=ItemType(loai),
        title=title,
        subtitle=_get(row, "phu_de"),
        isbn=_get(row, "isbn"),
        doi=_get(row, "doi"),
        publisher=_get(row, "nha_xuat_ban"),
        published_year=published_year,
        language=_get(row, "ngon_ngu"),
        abstract=_get(row, "tom_tat"),
    )
    db.add(item)
    db.flush()

    for name in _split_names(_get(row, "tac_gia")):
        author = _get_or_create_author(db, name)
        db.add(ItemAuthor(item_id=item.id, author_id=author.id))

    for name in _split_names(_get(row, "danh_muc")):
        category = _get_or_create_category(db, name)
        db.add(ItemCategory(item_id=item.id, category_id=category.id))

    so_ban_sao = _parse_int(_get(row, "so_ban_sao"), "so_ban_sao") or 1
    so_ban_sao = max(1, so_ban_sao)

    barcodes = _split_names(_get(row, "ma_vach"))
    prefix = item.isbn or item.doi or "ITM"
    for i in range(so_ban_sao):
        barcode = barcodes[i] if i < len(barcodes) else f"{prefix}-{uuid4().hex[:8].upper()}"
        db.add(Copy(item_id=item.id, barcode=barcode))

    return item


def import_items(db: Session, rows: list[dict]) -> BulkImportResult:
    created_ids: list[int] = []
    errors: list[BulkImportRowError] = []

    for idx, row in enumerate(rows, start=2):
        try:
            with db.begin_nested():
                item = _create_item_from_row(db, row)
                db.flush()
                created_ids.append(item.id)
        except RowValidationError as exc:
            errors.append(BulkImportRowError(row=idx, message=str(exc)))
        except IntegrityError:
            errors.append(
                BulkImportRowError(
                    row=idx, message="Dữ liệu trùng lặp (ISBN/DOI/mã vạch đã tồn tại)"
                )
            )

    db.commit()
    return BulkImportResult(
        created=len(created_ids), failed=len(errors), errors=errors, created_item_ids=created_ids
    )
