"""sprint 5.0: password reset + invite tokens (FR-M01-05/06), per-workspace tier thresholds (FR-M06-04)

Revision ID: f7a2b9c3d1e0
Revises: e5a1c0f4b2d7
Create Date: 2026-12-10 19:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'f7a2b9c3d1e0'
down_revision: Union[str, Sequence[str], None] = 'e5a1c0f4b2d7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('workspace') as batch:
        batch.add_column(sa.Column('hot_threshold', sa.Float(), nullable=False, server_default='75'))
        batch.add_column(sa.Column('warm_threshold', sa.Float(), nullable=False, server_default='50'))
    op.create_table(
        'account_token',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('token_hash', sa.String(64), nullable=False),
        sa.Column('workspace_id', sa.String(36), sa.ForeignKey('workspace.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', sa.String(36), sa.ForeignKey('app_user.id', ondelete='CASCADE'), nullable=True),
        sa.Column('email', sa.String(254), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_account_token_token_hash', 'account_token', ['token_hash'], unique=True)
    op.create_index('ix_account_token_workspace_id', 'account_token', ['workspace_id'])


def downgrade() -> None:
    op.drop_index('ix_account_token_workspace_id', 'account_token')
    op.drop_index('ix_account_token_token_hash', 'account_token')
    op.drop_table('account_token')
    with op.batch_alter_table('workspace') as batch:
        batch.drop_column('warm_threshold')
        batch.drop_column('hot_threshold')
