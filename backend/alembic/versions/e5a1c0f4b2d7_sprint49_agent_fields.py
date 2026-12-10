"""sprint 4.9: remember which lead columns the research agent filled (D-25)

Revision ID: e5a1c0f4b2d7
Revises: d4dc3726be4f
Create Date: 2026-12-10 10:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'e5a1c0f4b2d7'
down_revision: Union[str, Sequence[str], None] = 'd4dc3726be4f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # NULL = lead researched before 4.9 (unknown which columns the agent filled)
    with op.batch_alter_table('company') as batch:
        batch.add_column(sa.Column('agent_fields', sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('company') as batch:
        batch.drop_column('agent_fields')
