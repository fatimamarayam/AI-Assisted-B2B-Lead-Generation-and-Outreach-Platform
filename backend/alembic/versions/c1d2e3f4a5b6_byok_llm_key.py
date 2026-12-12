"""FR-M02-05: optional own LLM API key per workspace (encrypted)

Revision ID: c1d2e3f4a5b6
Revises: b7c8d9e0f1a2
Create Date: 2026-12-12 10:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'c1d2e3f4a5b6'
down_revision: Union[str, Sequence[str], None] = 'b7c8d9e0f1a2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('workspace') as b:
        b.add_column(sa.Column('llm_provider', sa.String(20), nullable=True))
        b.add_column(sa.Column('llm_model', sa.String(100), nullable=True))
        b.add_column(sa.Column('llm_api_key_enc', sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('workspace') as b:
        b.drop_column('llm_api_key_enc')
        b.drop_column('llm_model')
        b.drop_column('llm_provider')
