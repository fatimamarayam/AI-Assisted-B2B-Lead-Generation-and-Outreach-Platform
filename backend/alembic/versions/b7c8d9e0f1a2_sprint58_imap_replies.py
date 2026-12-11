"""sprint 5.8: read replies from the mailbox (IMAP)

Revision ID: b7c8d9e0f1a2
Revises: a1b2c3d4e5f6
Create Date: 2026-12-11 06:10:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'b7c8d9e0f1a2'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('mail_settings') as b:
        b.add_column(sa.Column('imap_enabled', sa.Boolean(), nullable=False, server_default=sa.false()))
        b.add_column(sa.Column('imap_host', sa.String(200), nullable=False, server_default=''))
        b.add_column(sa.Column('imap_port', sa.Integer(), nullable=False, server_default='993'))
        b.add_column(sa.Column('imap_username', sa.String(200), nullable=False, server_default=''))
        b.add_column(sa.Column('imap_password_enc', sa.Text(), nullable=False, server_default=''))
        b.add_column(sa.Column('imap_last_uid', sa.Integer(), nullable=False, server_default='0'))
        b.add_column(sa.Column('imap_checked_at', sa.DateTime(timezone=True), nullable=True))
        b.add_column(sa.Column('imap_error', sa.Text(), nullable=True))
    with op.batch_alter_table('reply') as b:
        b.add_column(sa.Column('source', sa.String(10), nullable=False, server_default='manual'))
        b.add_column(sa.Column('source_id', sa.String(300), nullable=True))
        b.create_index('ix_reply_source_id', ['source_id'])


def downgrade() -> None:
    with op.batch_alter_table('reply') as b:
        b.drop_index('ix_reply_source_id')
        b.drop_column('source_id')
        b.drop_column('source')
    with op.batch_alter_table('mail_settings') as b:
        for c in ('imap_error', 'imap_checked_at', 'imap_last_uid', 'imap_password_enc', 'imap_username',
                  'imap_port', 'imap_host', 'imap_enabled'):
            b.drop_column(c)
