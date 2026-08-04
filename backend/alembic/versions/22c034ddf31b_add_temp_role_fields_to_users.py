"""add temp role fields to users

Revision ID: 22c034ddf31b
Revises: 82120f7c456a
Create Date: 2026-08-04 10:20:18.201674

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '22c034ddf31b'
down_revision = '82120f7c456a'
branch_labels = None
depends_on = None


_FK_NAME = "fk_users_temp_role_granted_by_user_id_users"


def upgrade() -> None:
    op.add_column('users', sa.Column('temp_role', sa.Enum('admin', 'librarian', 'student', 'staff', name='user_temp_role', native_enum=False, create_constraint=True, length=20), nullable=True))
    op.add_column('users', sa.Column('temp_role_expires_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('users', sa.Column('temp_role_granted_by_user_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        _FK_NAME, 'users', 'users', ['temp_role_granted_by_user_id'], ['id'], ondelete='SET NULL'
    )


def downgrade() -> None:
    op.drop_constraint(_FK_NAME, 'users', type_='foreignkey')
    op.drop_column('users', 'temp_role_granted_by_user_id')
    op.drop_column('users', 'temp_role_expires_at')
    op.drop_column('users', 'temp_role')
