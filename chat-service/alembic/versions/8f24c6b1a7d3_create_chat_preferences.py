"""create chat_preferences

Revision ID: 8f24c6b1a7d3
Revises: 3c1a7e52d904
Create Date: 2026-12-20 17:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '8f24c6b1a7d3'
down_revision: Union[str, Sequence[str], None] = '3c1a7e52d904'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'chat_preferences',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('data', postgresql.JSONB(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('user_id'),
    )


def downgrade() -> None:
    op.drop_table('chat_preferences')
