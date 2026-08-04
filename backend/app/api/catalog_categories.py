from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.service import get_current_user, require_roles
from app.core.errors import ConflictError, NotFoundError
from app.deps import get_db
from app.models.catalog import Category, ItemCategory
from app.models.user import User, UserRole
from app.schemas.catalog import CategoryCreate, CategoryOut, CategoryUpdate
from app.services.audit import log_action

router = APIRouter(prefix="/categories", tags=["catalog"])

_write_roles = require_roles(UserRole.admin, UserRole.librarian)


def _get_category_or_404(db: Session, category_id: int) -> Category:
    category = db.get(Category, category_id)
    if category is None:
        raise NotFoundError("Category not found")
    return category


@router.post("", response_model=CategoryOut, status_code=201)
def create_category(
    body: CategoryCreate, db: Session = Depends(get_db), current_user: User = Depends(_write_roles)
) -> Category:
    if body.parent_id is not None:
        _get_category_or_404(db, body.parent_id)
    category = Category(name=body.name, parent_id=body.parent_id)
    db.add(category)
    db.flush()
    log_action(db, current_user, "category.create", target_type="category", target_id=category.id, detail=category.name)
    db.commit()
    db.refresh(category)
    return category


@router.get("", response_model=list[CategoryOut])
def list_categories(
    limit: int = Query(default=200, le=500),
    db: Session = Depends(get_db),
    _current=Depends(get_current_user),
) -> list[Category]:
    return list(db.execute(select(Category).order_by(Category.name).limit(limit)).scalars())


@router.get("/{category_id}", response_model=CategoryOut)
def get_category(
    category_id: int, db: Session = Depends(get_db), _current=Depends(get_current_user)
) -> Category:
    return _get_category_or_404(db, category_id)


@router.patch("/{category_id}", response_model=CategoryOut)
def update_category(
    category_id: int,
    body: CategoryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(_write_roles),
) -> Category:
    category = _get_category_or_404(db, category_id)
    if body.parent_id is not None:
        if body.parent_id == category_id:
            raise ConflictError("Category cannot be its own parent")
        _get_category_or_404(db, body.parent_id)
        category.parent_id = body.parent_id
    if body.name is not None:
        category.name = body.name
    log_action(db, current_user, "category.update", target_type="category", target_id=category.id, detail=category.name)
    db.commit()
    db.refresh(category)
    return category


@router.delete("/{category_id}", status_code=204)
def delete_category(
    category_id: int, db: Session = Depends(get_db), current_user: User = Depends(_write_roles)
) -> None:
    category = _get_category_or_404(db, category_id)
    has_children = db.execute(select(Category).where(Category.parent_id == category_id)).first()
    if has_children is not None:
        raise ConflictError("Category has child categories")
    linked = db.execute(select(ItemCategory).where(ItemCategory.category_id == category_id)).first()
    if linked is not None:
        raise ConflictError("Category is referenced by at least one item")
    log_action(db, current_user, "category.delete", target_type="category", target_id=category.id, detail=category.name)
    db.delete(category)
    db.commit()
