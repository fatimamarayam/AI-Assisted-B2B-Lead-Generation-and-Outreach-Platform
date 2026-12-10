"""sprint 5.1: embedding cache for SemanticScore (FR-M06-03)

Revision ID: a1b2c3d4e5f6
Revises: f7a2b9c3d1e0
Create Date: 2026-12-10 20:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = 'f7a2b9c3d1e0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'embedding_cache',
        sa.Column('text_hash', sa.String(64), primary_key=True),
        sa.Column('model', sa.String(80), nullable=False),
        sa.Column('vector', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table('embedding_cache')
