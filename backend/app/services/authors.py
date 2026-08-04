from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import Author
from app.services.text_normalize import normalize_vi


def get_or_create_author(db: Session, name: str) -> Author:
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
