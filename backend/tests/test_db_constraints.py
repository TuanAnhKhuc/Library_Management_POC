import pytest
from sqlalchemy.exc import IntegrityError

from app.models.catalog import Item, ItemType
from app.models.user import MemberProfile, MemberType, User, UserRole


def test_borrow_limit_must_be_positive(db_session):
    user = User(email="ck-borrow@example.com", display_name="CK Borrow", role=UserRole.student)
    db_session.add(user)
    db_session.flush()

    db_session.add(
        MemberProfile(
            user_id=user.id, member_code="CK000001", member_type=MemberType.student, borrow_limit=0
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_published_year_must_be_in_reasonable_range(db_session):
    db_session.add(Item(type=ItemType.book, title="Sách năm không hợp lệ", published_year=50))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_published_year_null_is_allowed(db_session):
    item = Item(type=ItemType.book, title="Sách chưa rõ năm xuất bản", published_year=None)
    db_session.add(item)
    db_session.flush()  # không raise
    assert item.id is not None
