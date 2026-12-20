"""Hospital lead attributes (20 Dec supervisor meeting): region, beds, estimated IT budget

Revision ID: d2e3f4a5b6c7
Revises: c1d2e3f4a5b6
Create Date: 2026-12-20 10:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'd2e3f4a5b6c7'
down_revision: Union[str, Sequence[str], None] = 'c1d2e3f4a5b6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('company') as b:
        b.add_column(sa.Column('region', sa.String(80), nullable=True))
        b.add_column(sa.Column('beds', sa.Integer(), nullable=True))
        b.add_column(sa.Column('budget_usd', sa.BigInteger(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('company') as b:
        b.drop_column('budget_usd')
        b.drop_column('beds')
        b.drop_column('region')
