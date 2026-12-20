"""create chat tables

Revision ID: 3c1a7e52d904
Revises:
Create Date: 2026-12-20 15:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '3c1a7e52d904'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'chat_conversations',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        'ix_chat_conversations_user_updated', 'chat_conversations', ['user_id', 'updated_at']
    )
    op.create_table(
        'chat_messages',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('conversation_id', sa.Uuid(), nullable=False),
        sa.Column('role', sa.Enum('USER', 'ASSISTANT', name='chat_role_enum'), nullable=False),
        sa.Column(
            'status', sa.Enum('OK', 'BLOCKED', 'ERROR', name='chat_status_enum'), nullable=False
        ),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('product_ids', postgresql.JSONB(), nullable=False),
        sa.Column('model', sa.String(length=64), nullable=True),
        sa.Column('gemini_calls', sa.Integer(), nullable=False),
        sa.Column('prompt_tokens', sa.Integer(), nullable=False),
        sa.Column('output_tokens', sa.Integer(), nullable=False),
        sa.Column('latency_ms', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ['conversation_id'], ['chat_conversations.id'], ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        'ix_chat_messages_conversation_created', 'chat_messages', ['conversation_id', 'created_at']
    )
    op.create_index('ix_chat_messages_created_at', 'chat_messages', ['created_at'])


def downgrade() -> None:
    op.drop_table('chat_messages')
    op.drop_table('chat_conversations')
    op.execute('DROP TYPE chat_status_enum')
    op.execute('DROP TYPE chat_role_enum')
