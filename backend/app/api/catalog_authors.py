from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.service import get_current_user, require_roles
from app.core.errors import ConflictError, NotFoundError
from app.deps import get_db
from app.models.catalog import Author, ItemAuthor
from app.models.user import User, UserRole
from app.schemas.catalog import AuthorCreate, AuthorOut, AuthorUpdate
from app.services.audit import log_action
from app.services.text_normalize import normalize_vi

router = APIRouter(prefix="/authors", tags=["catalog"])

_write_roles = require_roles(UserRole.admin, UserRole.librarian)


def _get_author_or_404(db: Session, author_id: int) -> Author:
    author = db.get(Author, author_id)
    if author is None:
        raise NotFoundError("Author not found")
    return author


@router.post("", response_model=AuthorOut, status_code=201)
def create_author(
    body: AuthorCreate, db: Session = Depends(get_db), current_user: User = Depends(_write_roles)
) -> Author:
    author = Author(full_name=body.full_name, name_normalized=normalize_vi(body.full_name))
    db.add(author)
    db.flush()
    log_action(db, current_user, "author.create", target_type="author", target_id=author.id, detail=author.full_name)
    db.commit()
    db.refresh(author)
    return author


@router.get("", response_model=list[AuthorOut])
def list_authors(
    q: str | None = Query(default=None),
    limit: int = Query(default=200, le=500),
    db: Session = Depends(get_db),
    _current=Depends(get_current_user),
) -> list[Author]:
    stmt = select(Author).order_by(Author.full_name).limit(limit)
    if q:
        stmt = stmt.where(Author.name_normalized.ilike(f"%{normalize_vi(q)}%"))
    return list(db.execute(stmt).scalars())


@router.get("/{author_id}", response_model=AuthorOut)
def get_author(
    author_id: int, db: Session = Depends(get_db), _current=Depends(get_current_user)
) -> Author:
    return _get_author_or_404(db, author_id)


@router.patch("/{author_id}", response_model=AuthorOut)
def update_author(
    author_id: int,
    body: AuthorUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(_write_roles),
) -> Author:
    author = _get_author_or_404(db, author_id)
    if body.full_name is not None:
        author.full_name = body.full_name
        author.name_normalized = normalize_vi(body.full_name)
    log_action(db, current_user, "author.update", target_type="author", target_id=author.id, detail=author.full_name)
    db.commit()
    db.refresh(author)
    return author


@router.delete("/{author_id}", status_code=204)
def delete_author(
    author_id: int, db: Session = Depends(get_db), current_user: User = Depends(_write_roles)
) -> None:
    author = _get_author_or_404(db, author_id)
    linked = db.execute(select(ItemAuthor).where(ItemAuthor.author_id == author_id)).first()
    if linked is not None:
        raise ConflictError("Author is referenced by at least one item")
    log_action(db, current_user, "author.delete", target_type="author", target_id=author.id, detail=author.full_name)
    db.delete(author)
    db.commit()
