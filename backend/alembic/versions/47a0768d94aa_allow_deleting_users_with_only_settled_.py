"""allow deleting users with only settled loan and reservation history

Revision ID: 47a0768d94aa
Revises: 8adce4ec4038
Create Date: 2026-08-05 09:38:56.626036

member_user_id trên loans/reservations (và requested_by_user_id trên loans)
đổi từ ondelete=RESTRICT sang SET NULL — trước đây chặn xoá User vĩnh viễn
nếu từng có bất kỳ Loan/Reservation nào, kể cả đã kết thúc hoàn toàn
(returned/rejected/cancelled/fulfilled/expired). Để không mất "ai đã mượn"
trong lịch sử cũ, snapshot member_display_name/member_email/member_code vào
cả 2 bảng trước khi nới FK — cùng triết lý với AuditLog.actor_display_name/
actor_email. requested_by_user_id không cần snapshot: field này chưa từng
được đọc/hiển thị ở đâu trong codebase, chỉ cần không chặn xoá tài khoản.

Theo đúng pattern 3 bước cho migration trên bảng đã có dữ liệu (thêm cột
nullable -> backfill -> SET NOT NULL) đã ghi trong docs/ops-runbook.md.
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '47a0768d94aa'
down_revision = '8adce4ec4038'
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("loans", "reservations"):
        op.add_column(table, sa.Column("member_display_name", sa.String(length=255), nullable=True))
        op.add_column(table, sa.Column("member_email", sa.String(length=255), nullable=True))
        op.add_column(table, sa.Column("member_code", sa.String(length=50), nullable=True))

    op.execute(
        """
        UPDATE loans SET
            member_display_name = u.display_name,
            member_email = u.email,
            member_code = mp.member_code
        FROM users u
        LEFT JOIN member_profiles mp ON mp.user_id = u.id
        WHERE loans.member_user_id = u.id
        """
    )
    op.execute(
        """
        UPDATE reservations SET
            member_display_name = u.display_name,
            member_email = u.email,
            member_code = mp.member_code
        FROM users u
        LEFT JOIN member_profiles mp ON mp.user_id = u.id
        WHERE reservations.member_user_id = u.id
        """
    )

    for table in ("loans", "reservations"):
        op.alter_column(table, "member_display_name", nullable=False)
        op.alter_column(table, "member_email", nullable=False)

    op.drop_constraint("loans_member_user_id_fkey", "loans", type_="foreignkey")
    op.alter_column("loans", "member_user_id", nullable=True)
    op.create_foreign_key(
        "loans_member_user_id_fkey", "loans", "users", ["member_user_id"], ["id"], ondelete="SET NULL"
    )

    op.drop_constraint("loans_requested_by_user_id_fkey", "loans", type_="foreignkey")
    op.alter_column("loans", "requested_by_user_id", nullable=True)
    op.create_foreign_key(
        "loans_requested_by_user_id_fkey",
        "loans",
        "users",
        ["requested_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.drop_constraint("reservations_member_user_id_fkey", "reservations", type_="foreignkey")
    op.alter_column("reservations", "member_user_id", nullable=True)
    op.create_foreign_key(
        "reservations_member_user_id_fkey",
        "reservations",
        "users",
        ["member_user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    # Đảo ngược FK trước, cột sau. Sẽ lỗi nếu đã có member_user_id/
    # requested_by_user_id NULL thật trong dữ liệu (tài khoản đã bị xoá sau
    # khi upgrade) — chấp nhận, không cố xử lý mất mát dữ liệu khi downgrade,
    # cùng cách các migration khác trong repo xử lý.
    op.drop_constraint("reservations_member_user_id_fkey", "reservations", type_="foreignkey")
    op.alter_column("reservations", "member_user_id", nullable=False)
    op.create_foreign_key(
        "reservations_member_user_id_fkey",
        "reservations",
        "users",
        ["member_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.drop_constraint("loans_requested_by_user_id_fkey", "loans", type_="foreignkey")
    op.alter_column("loans", "requested_by_user_id", nullable=False)
    op.create_foreign_key(
        "loans_requested_by_user_id_fkey",
        "loans",
        "users",
        ["requested_by_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.drop_constraint("loans_member_user_id_fkey", "loans", type_="foreignkey")
    op.alter_column("loans", "member_user_id", nullable=False)
    op.create_foreign_key(
        "loans_member_user_id_fkey", "loans", "users", ["member_user_id"], ["id"], ondelete="RESTRICT"
    )

    for table in ("loans", "reservations"):
        op.drop_column(table, "member_code")
        op.drop_column(table, "member_email")
        op.drop_column(table, "member_display_name")
