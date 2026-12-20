"""Campaign sequences (follow-up delays) and sending window

Revision ID: f4a5b6c7d8e9
Revises: e3f4a5b6c7d8
Create Date: 2026-12-20 12:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'f4a5b6c7d8e9'
down_revision: Union[str, Sequence[str], None] = 'e3f4a5b6c7d8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('campaign') as b:
        b.add_column(sa.Column('followup_days', sa.JSON(), nullable=True))
        b.add_column(sa.Column('send_days', sa.JSON(), nullable=True))
        b.add_column(sa.Column('send_start_hour', sa.Integer(), nullable=True))
        b.add_column(sa.Column('send_end_hour', sa.Integer(), nullable=True))
        b.add_column(sa.Column('timezone', sa.String(60), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('campaign') as b:
        for c in ('timezone', 'send_end_hour', 'send_start_hour', 'send_days', 'followup_days'):
            b.drop_column(c)
