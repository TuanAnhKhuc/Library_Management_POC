"""add reservations table and on_hold copy status

Revision ID: 8adce4ec4038
Revises: 3f51a50522f5
Create Date: 2026-08-05 07:19:37.388908

Bảng reservations mới được tạo thẳng ở dạng VARCHAR + CHECK (không qua native
Postgres ENUM trung gian) — đúng convention cuối cùng đã áp dụng cho các bảng
khác từ migration 6041ce6bcaca. copy_status thêm giá trị 'on_hold' (giữ chỗ
cho người đầu hàng đợi đặt trước) theo đúng pattern autogenerate-không-thấy-
đổi-CHECK-constraint đã dùng ở 3f51a50522f5.
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '8adce4ec4038'
down_revision = '3f51a50522f5'
branch_labels = None
depends_on = None

_RESERVATION_STATUSES = ("waiting", "ready", "fulfilled", "cancelled", "expired")
_OLD_COPY_STATUSES = ("available", "borrowed", "lost", "damaged", "reserved")
_NEW_COPY_STATUSES = _OLD_COPY_STATUSES + ("on_hold",)


def upgrade() -> None:
    op.create_table(
        "reservations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("member_user_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("held_copy_id", sa.Integer(), nullable=True),
        sa.Column("ready_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pickup_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fulfilled_loan_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["item_id"], ["items.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["member_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["held_copy_id"], ["copies.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["fulfilled_loan_id"], ["loans.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reservations_item_id", "reservations", ["item_id"], unique=False)
    op.create_index(
        "ix_reservations_member_user_id", "reservations", ["member_user_id"], unique=False
    )
    op.create_index(
        "ix_reservations_item_status", "reservations", ["item_id", "status"], unique=False
    )
    values_sql = ", ".join(f"'{v}'" for v in _RESERVATION_STATUSES)
    op.create_check_constraint("reservation_status", "reservations", f"status IN ({values_sql})")

    new_values_sql = ", ".join(f"'{v}'" for v in _NEW_COPY_STATUSES)
    op.drop_constraint("copy_status", "copies", type_="check")
    op.create_check_constraint("copy_status", "copies", f"status IN ({new_values_sql})")


def downgrade() -> None:
    old_values_sql = ", ".join(f"'{v}'" for v in _OLD_COPY_STATUSES)
    op.drop_constraint("copy_status", "copies", type_="check")
    op.create_check_constraint("copy_status", "copies", f"status IN ({old_values_sql})")

    op.drop_index("ix_reservations_item_status", table_name="reservations")
    op.drop_index("ix_reservations_member_user_id", table_name="reservations")
    op.drop_index("ix_reservations_item_id", table_name="reservations")
    op.drop_table("reservations")
