import os

# Phải set trước khi import bất kỳ module nào trong app.* — Settings đọc
# DATABASE_URL ngay lúc import (app.core.config / app.core.db).
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://library:library@localhost:5433/library_test"
)
# Bucket MinIO riêng cho test — không lẫn với dữ liệu dev, tự tạo qua lifespan startup.
os.environ["MINIO_BUCKET"] = "library-test"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.auth.local import LocalAuthProvider
from app.auth.service import create_access_token
from app.core.db import Base
from app.core.rate_limit import limiter
from app.deps import get_db
from app.main import app
from app.models.user import UserRole

# app.main -> app.api.auth/catalog_* đã import toàn bộ app.models nên
# Base.metadata lúc này đã có đủ bảng.

engine = create_engine(os.environ["DATABASE_URL"], future=True)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

# create_all() không chạy được CREATE EXTENSION/hàm/expression-index (chỉ có
# trong migration dạng op.execute thô) — bổ sung thủ công ở đây cho DB test.
_RAW_SEARCH_SETUP = [
    "CREATE EXTENSION IF NOT EXISTS unaccent",
    "CREATE EXTENSION IF NOT EXISTS pg_trgm",
    """
    CREATE OR REPLACE FUNCTION immutable_unaccent(text) RETURNS text
      LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS
      $$ SELECT unaccent('unaccent', $1) $$
    """,
]
_RAW_SEARCH_INDEXES = [
    "CREATE INDEX IF NOT EXISTS ix_items_title_trgm ON items USING gin (lower(immutable_unaccent(title)) gin_trgm_ops)",
    "CREATE INDEX IF NOT EXISTS ix_authors_name_normalized_trgm ON authors USING gin (name_normalized gin_trgm_ops)",
    "CREATE INDEX IF NOT EXISTS ix_copies_item_available ON copies (item_id) WHERE status = 'available'",
]


@pytest.fixture(scope="session", autouse=True)
def _schema():
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        for stmt in _RAW_SEARCH_SETUP + _RAW_SEARCH_INDEXES:
            conn.execute(text(stmt))
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    # TestClient gọi mọi request từ cùng 1 "IP" giả lập, nên bộ đếm rate-limit
    # của /auth/login và /auth/register sẽ cộng dồn xuyên suốt cả session nếu
    # không reset — làm các test không liên quan tự nhiên dính 429.
    limiter.reset()
    yield


@pytest.fixture()
def db_session():
    connection = engine.connect()
    trans = connection.begin()
    # join_transaction_mode="create_savepoint": business logic gọi db.commit()
    # bình thường, nhưng thực chất chỉ commit vào 1 SAVEPOINT — transaction
    # ngoài cùng vẫn rollback được ở cuối test để cô lập hoàn toàn giữa các test.
    session = TestingSessionLocal(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        trans.rollback()
        connection.close()


@pytest.fixture()
def client(db_session):
    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _auth_headers(db_session, role: UserRole, email: str) -> dict:
    user = LocalAuthProvider().register(
        db_session,
        email=email,
        password="testpass123",
        display_name=f"{role.value} fixture",
        role=role,
    )
    token = create_access_token(user.id)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def admin_headers(db_session):
    return _auth_headers(db_session, UserRole.admin, "admin-fixture@example.com")


@pytest.fixture()
def librarian_headers(db_session):
    return _auth_headers(db_session, UserRole.librarian, "librarian-fixture@example.com")


@pytest.fixture()
def student_headers(db_session):
    return _auth_headers(db_session, UserRole.student, "student-fixture@example.com")
