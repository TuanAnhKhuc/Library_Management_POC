from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session, selectinload

from app.models.catalog import Author, Item, ItemAuthor, ItemCategory, ItemType
from app.services.availability import (
    available_copies_subquery,
    borrow_count_subquery,
    has_digital_subquery,
    total_copies_subquery,
)
from app.services.text_normalize import normalize_vi

SortOption = Literal["title", "newest", "popular"]


def search_items(
    db: Session,
    *,
    q: str | None = None,
    type: ItemType | None = None,
    category_id: int | None = None,
    author_id: int | None = None,
    available_only: bool = False,
    sort: SortOption = "title",
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Row], int]:
    conditions = []

    if q:
        q_normalized = normalize_vi(q)
        title_expr = func.lower(func.immutable_unaccent(Item.title))
        author_match = (
            select(ItemAuthor.item_id)
            .join(Author, Author.id == ItemAuthor.author_id)
            .where(ItemAuthor.item_id == Item.id, Author.name_normalized.ilike(f"%{q_normalized}%"))
            .correlate(Item)
            .exists()
        )
        conditions.append(or_(title_expr.ilike(f"%{q_normalized}%"), author_match))

    if type is not None:
        conditions.append(Item.type == type)

    if category_id is not None:
        conditions.append(
            select(ItemCategory.item_id)
            .where(ItemCategory.item_id == Item.id, ItemCategory.category_id == category_id)
            .correlate(Item)
            .exists()
        )

    if author_id is not None:
        conditions.append(
            select(ItemAuthor.item_id)
            .where(ItemAuthor.item_id == Item.id, ItemAuthor.author_id == author_id)
            .correlate(Item)
            .exists()
        )

    available_copies = available_copies_subquery()
    has_digital = has_digital_subquery()
    if available_only:
        conditions.append(or_(available_copies > 0, has_digital > 0))

    total = db.execute(select(func.count(Item.id)).where(*conditions)).scalar_one()

    if sort == "newest":
        order_by = (Item.created_at.desc(), Item.title)
    elif sort == "popular":
        order_by = (borrow_count_subquery().desc(), Item.title)
    else:
        order_by = (Item.title,)

    total_copies = total_copies_subquery()
    page_stmt = (
        select(
            Item,
            total_copies.label("total_copies"),
            available_copies.label("available_copies"),
            has_digital.label("has_digital"),
        )
        # Tránh N+1: item.authors/item.categories được truy cập cho từng dòng
        # kết quả ngay sau đây (catalog_items.py) — không eager-load thì mỗi
        # item lazy-load riêng, 1 trang 20 kết quả tốn thêm ~40 query phụ.
        .options(
            selectinload(Item.author_links).selectinload(ItemAuthor.author),
            selectinload(Item.category_links).selectinload(ItemCategory.category),
        )
        .where(*conditions)
        .order_by(*order_by)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = db.execute(page_stmt).all()
    return rows, total
