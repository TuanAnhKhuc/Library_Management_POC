"""convert enums to varchar+check, add indexes and checksum

Revision ID: 6041ce6bcaca
Revises: db3d8511e1b4
Create Date: 2026-07-24 14:06:28.835927

Chuyển 7 native Postgres ENUM sang VARCHAR + CHECK constraint
(native_enum=False, create_constraint=True) — thêm giá trị enum mới sau này
chỉ cần đổi CHECK constraint (migration bình thường), không cần ALTER TYPE
(không chạy được trong transaction, không rollback được, rủi ro cao khi bảng
đã có dữ liệu thật).

Tên CHECK constraint dùng đúng giá trị `name=` đã đặt trong mapped_column ở
models/*.py (SQLAlchemy dùng chính giá trị này làm tên constraint khi
native_enum=False — đã xác nhận bằng cách compile thử DDL thật).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '6041ce6bcaca'
down_revision = 'db3d8511e1b4'
branch_labels = None
depends_on = None


# (bảng, cột, tên_constraint, tuple giá trị hợp lệ)
_ENUM_COLUMNS = [
    ("users", "role", "user_role", ("admin", "librarian", "student", "staff")),
    ("auth_identities", "provider", "auth_provider_type", ("local",)),
    ("copies", "status", "copy_status", ("available", "borrowed", "lost", "damaged", "reserved")),
    ("items", "type", "item_type", ("book", "thesis", "paper")),
    ("loans", "status", "loan_status", ("requested", "borrowed", "returned", "rejected", "cancelled")),
    ("member_profiles", "member_type", "member_type", ("student", "staff", "faculty")),
    ("member_profiles", "status", "member_status", ("active", "suspended")),
]


def upgrade() -> None:
    # Index partial ix_copies_item_available có predicate "status = 'available'"
    # được lưu với kiểu literal cố định copy_status — ALTER COLUMN TYPE bên dưới
    # sẽ rebuild predicate này và vỡ nếu không xoá trước rồi tạo lại sau khi
    # cột đã là VARCHAR (lúc đó literal so sánh là text thường, khớp với khai
    # báo Index() trong models/catalog.py::Copy).
    op.drop_index("ix_copies_item_available", table_name="copies")

    for table, column, constraint_name, values in _ENUM_COLUMNS:
        op.alter_column(
            table,
            column,
            existing_type=sa.Enum(*values, name=constraint_name),
            type_=sa.String(length=20),
            postgresql_using=f"{column}::text",
        )
        values_sql = ", ".join(f"'{v}'" for v in values)
        op.create_check_constraint(constraint_name, table, f"{column} IN ({values_sql})")

    op.create_index(
        "ix_copies_item_available", "copies", ["item_id"], postgresql_where=sa.text("status = 'available'")
    )

    for _, _, constraint_name, _ in _ENUM_COLUMNS:
        op.execute(f"DROP TYPE {constraint_name}")

    # checksum_sha256: bảng digital_resources đã có dữ liệu (POC đã upload thử)
    # nên không thể add thẳng NOT NULL — theo đúng pattern 3 bước (nullable ->
    # backfill -> NOT NULL) sẽ ghi vào docs/ops-runbook.md cho các migration sau.
    op.add_column("digital_resources", sa.Column("checksum_sha256", sa.String(length=64), nullable=True))
    op.execute(
        "UPDATE digital_resources SET checksum_sha256 = 'legacy-unknown' WHERE checksum_sha256 IS NULL"
    )
    op.alter_column("digital_resources", "checksum_sha256", nullable=False)

    op.create_check_constraint(
        "ck_member_profiles_borrow_limit_positive", "member_profiles", "borrow_limit > 0"
    )
    op.create_check_constraint(
        "ck_items_published_year_range",
        "items",
        "published_year IS NULL OR (published_year BETWEEN 1000 AND 2100)",
    )

    op.drop_index("ix_loans_status", table_name="loans")
    op.create_index("ix_loans_status_due_at", "loans", ["status", "due_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_loans_status_due_at", table_name="loans")
    op.create_index("ix_loans_status", "loans", ["status"], unique=False)

    op.drop_constraint("ck_items_published_year_range", "items", type_="check")
    op.drop_constraint("ck_member_profiles_borrow_limit_positive", "member_profiles", type_="check")

    op.drop_column("digital_resources", "checksum_sha256")

    op.drop_index("ix_copies_item_available", table_name="copies")

    for table, column, constraint_name, values in _ENUM_COLUMNS:
        op.drop_constraint(constraint_name, table, type_="check")
        enum_type = postgresql.ENUM(*values, name=constraint_name)
        enum_type.create(op.get_bind(), checkfirst=True)
        op.alter_column(
            table,
            column,
            existing_type=sa.String(length=20),
            type_=enum_type,
            postgresql_using=f"{column}::{constraint_name}",
        )

    op.create_index(
        "ix_copies_item_available", "copies", ["item_id"], postgresql_where=sa.text("status = 'available'")
    )
