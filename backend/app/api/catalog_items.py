from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, selectinload

from app.auth.service import get_current_user, require_roles
from app.core.errors import NotFoundError
from app.deps import get_db
from app.models.catalog import Author, Category, CopyStatus, Item, ItemAuthor, ItemCategory, ItemType
from app.models.user import User, UserRole
from app.schemas.catalog import (
    AuthorOut,
    CategoryOut,
    DigitalResourceOut,
    ItemAvailability,
    ItemCreate,
    ItemDetailOut,
    ItemOut,
    ItemSearchResponse,
    ItemSearchResult,
    ItemUpdate,
)
from app.api.catalog_copies import LOAN_EAGER_LOAD, to_copy_out
from app.services import storage
from app.services.audit import log_action
from app.services.search import SortOption, search_items

router = APIRouter(prefix="/items", tags=["catalog"])

_write_roles = require_roles(UserRole.admin, UserRole.librarian)


def _get_item_or_404(db: Session, item_id: int) -> Item:
    item = db.get(Item, item_id)
    if item is None:
        raise NotFoundError("Item not found")
    return item


def _set_authors(db: Session, item: Item, author_ids: list[int]) -> None:
    for author_id in author_ids:
        if db.get(Author, author_id) is None:
            raise NotFoundError(f"Author {author_id} not found")
    item.author_links = [
        ItemAuthor(item_id=item.id, author_id=author_id, author_order=order)
        for order, author_id in enumerate(author_ids)
    ]


def _set_categories(db: Session, item: Item, category_ids: list[int]) -> None:
    for category_id in category_ids:
        if db.get(Category, category_id) is None:
            raise NotFoundError(f"Category {category_id} not found")
    item.category_links = [
        ItemCategory(item_id=item.id, category_id=category_id) for category_id in category_ids
    ]


@router.post("", response_model=ItemOut, status_code=201)
def create_item(
    body: ItemCreate, db: Session = Depends(get_db), current_user: User = Depends(_write_roles)
) -> Item:
    item = Item(
        type=body.type,
        title=body.title,
        subtitle=body.subtitle,
        isbn=body.isbn,
        doi=body.doi,
        publisher=body.publisher,
        published_year=body.published_year,
        language=body.language,
        abstract=body.abstract,
    )
    db.add(item)
    db.flush()
    _set_authors(db, item, body.author_ids)
    _set_categories(db, item, body.category_ids)
    log_action(db, current_user, "item.create", target_type="item", target_id=item.id, detail=item.title)
    db.commit()
    db.refresh(item)
    return item


@router.get("", response_model=ItemSearchResponse)
def search_items_endpoint(
    q: str | None = Query(default=None),
    type: ItemType | None = Query(default=None),
    category_id: int | None = Query(default=None),
    author_id: int | None = Query(default=None),
    available_only: bool = Query(default=False),
    sort: SortOption = Query(default="title"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current=Depends(get_current_user),
) -> ItemSearchResponse:
    rows, total = search_items(
        db,
        q=q,
        type=type,
        category_id=category_id,
        author_id=author_id,
        available_only=available_only,
        sort=sort,
        page=page,
        page_size=page_size,
    )
    results = [
        ItemSearchResult(
            id=item.id,
            type=item.type,
            title=item.title,
            subtitle=item.subtitle,
            authors=[AuthorOut.model_validate(a) for a in item.authors],
            categories=[CategoryOut.model_validate(c) for c in item.categories],
            total_copies=total_copies,
            available_copies=available_copies,
            has_digital_resource=has_digital > 0,
        )
        for item, total_copies, available_copies, has_digital in rows
    ]
    return ItemSearchResponse(items=results, total=total, page=page, page_size=page_size)


@router.get("/{item_id}", response_model=ItemDetailOut)
def get_item(
    item_id: int, db: Session = Depends(get_db), _current=Depends(get_current_user)
) -> ItemDetailOut:
    item = db.get(Item, item_id, options=[selectinload(Item.copies).options(LOAN_EAGER_LOAD)])
    if item is None:
        raise NotFoundError("Item not found")
    available = sum(1 for c in item.copies if c.status == CopyStatus.available)
    return ItemDetailOut(
        id=item.id,
        type=item.type,
        title=item.title,
        subtitle=item.subtitle,
        isbn=item.isbn,
        doi=item.doi,
        publisher=item.publisher,
        published_year=item.published_year,
        language=item.language,
        abstract=item.abstract,
        authors=[AuthorOut.model_validate(a) for a in item.authors],
        categories=[CategoryOut.model_validate(c) for c in item.categories],
        created_at=item.created_at,
        updated_at=item.updated_at,
        copies=[to_copy_out(c) for c in item.copies],
        digital_resources=[DigitalResourceOut.model_validate(d) for d in item.digital_resources],
        availability=ItemAvailability(
            total_copies=len(item.copies),
            available_copies=available,
            has_digital_resource=len(item.digital_resources) > 0,
        ),
    )


@router.patch("/{item_id}", response_model=ItemOut)
def update_item(
    item_id: int,
    body: ItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(_write_roles),
) -> Item:
    item = _get_item_or_404(db, item_id)
    data = body.model_dump(exclude_unset=True, exclude={"author_ids", "category_ids"})
    for field, value in data.items():
        setattr(item, field, value)
    if body.author_ids is not None:
        _set_authors(db, item, body.author_ids)
    if body.category_ids is not None:
        _set_categories(db, item, body.category_ids)
    log_action(db, current_user, "item.update", target_type="item", target_id=item.id, detail=item.title)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=204)
def delete_item(
    item_id: int, db: Session = Depends(get_db), current_user: User = Depends(_write_roles)
) -> None:
    item = _get_item_or_404(db, item_id)
    for resource in item.digital_resources:
        storage.delete_object(resource.object_key)
    log_action(db, current_user, "item.delete", target_type="item", target_id=item.id, detail=item.title)
    db.delete(item)
    db.commit()
