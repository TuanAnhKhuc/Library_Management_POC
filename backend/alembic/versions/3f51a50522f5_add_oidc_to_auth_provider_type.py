"""add oidc to auth provider type

Revision ID: 3f51a50522f5
Revises: d1cfeb0c3d2f
Create Date: 2026-08-04 11:19:59.554673

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '3f51a50522f5'
down_revision = 'd1cfeb0c3d2f'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Autogenerate không diff được nội dung CHECK constraint (chỉ so sánh có/
    # không có constraint cùng tên) — viết tay drop/create lại theo đúng giá
    # trị enum mới của AuthProviderType.
    op.drop_constraint("auth_provider_type", "auth_identities", type_="check")
    op.create_check_constraint(
        "auth_provider_type", "auth_identities", "provider IN ('local', 'oidc')"
    )


def downgrade() -> None:
    op.drop_constraint("auth_provider_type", "auth_identities", type_="check")
    op.create_check_constraint(
        "auth_provider_type", "auth_identities", "provider = 'local'"
    )
