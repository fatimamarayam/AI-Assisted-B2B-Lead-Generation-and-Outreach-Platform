"""Contacts with verified emails (email finder, domain search, verifier)

Revision ID: e3f4a5b6c7d8
Revises: d2e3f4a5b6c7
Create Date: 2026-12-20 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'e3f4a5b6c7d8'
down_revision: Union[str, Sequence[str], None] = 'd2e3f4a5b6c7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'contact',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('workspace_id', sa.String(36), nullable=False, index=True),
        sa.Column('company_id', sa.String(36), sa.ForeignKey('company.id', ondelete='CASCADE'), index=True),
        sa.Column('name', sa.String(200), nullable=False, server_default=''),
        sa.Column('title', sa.String(200), nullable=False, server_default=''),
        sa.Column('email', sa.String(254), nullable=False, server_default=''),
        sa.Column('email_type', sa.String(20), nullable=False, server_default='personal'),
        sa.Column('email_status', sa.String(20), nullable=False, server_default='unverified'),
        sa.Column('confidence', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('source_url', sa.Text(), nullable=False, server_default=''),
        sa.Column('origin', sa.String(20), nullable=False, server_default='user'),
        sa.Column('verified_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table('contact')
