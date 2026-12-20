"""drop s3_key from face_analyses

Revision ID: c17be5efd074
Revises: 99c6b667e122
Create Date: 2026-12-19 10:59:22.612183

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c17be5efd074'
down_revision: Union[str, Sequence[str], None] = '99c6b667e122'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Face photos are no longer stored; the old keys are dropped for good.
    op.drop_column('face_analyses', 's3_key')


def downgrade() -> None:
    """Downgrade schema."""
    # Nullable: the dropped keys can't be restored, so old rows get NULL.
    op.add_column('face_analyses', sa.Column('s3_key', sa.String(), nullable=True))
