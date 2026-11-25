"""initial_schema

Revision ID: a8850c5a1310
Revises: 
Create Date: 2026-11-21 19:29:48.474842

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import String, DateTime, ForeignKey, ForeignKeyConstraint, Text, JSON, Boolean, UniqueConstraint, Index


# revision identifiers, used by Alembic.
revision: str = 'a8850c5a1310'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    op.create_table(
        'agencies',
        sa.Column('id', String(36), primary_key=True),
        sa.Column('name', String(160)),
        sa.Column('created_at', DateTime(timezone=True), server_default='now'),
    )

    op.create_table(
        'users',
        sa.Column('id', String(36), primary_key=True),
        sa.Column('email', String(255), unique=True, index=True),
        sa.Column('password_hash', String(255)),
        sa.Column('full_name', String(160), server_default=''),
        sa.Column('is_active', Boolean, server_default='true'),
        sa.Column('created_at', DateTime(timezone=True), server_default='now'),
    )

    op.create_table(
        'memberships',
        sa.Column('id', String(36), primary_key=True),
        sa.Column('agency_id', String(36), ForeignKey('agencies.id', ondelete='CASCADE'), index=True),
        sa.Column('user_id', String(36), ForeignKey('users.id', ondelete='CASCADE'), index=True),
        sa.Column('role', String(30), server_default='member'),
        __table_args__=(sa.UniqueConstraint('agency_id', 'user_id'),),
    )

    op.create_table(
        'client_workspaces',
        sa.Column('id', String(36), primary_key=True),
        sa.Column('agency_id', String(36), ForeignKey('agencies.id', ondelete='CASCADE'), index=True),
        sa.Column('name', String(160)),
        sa.Column('status', String(30), server_default='active'),
        sa.Column('created_at', DateTime(timezone=True), server_default='now'),
        __table_args__=(sa.UniqueConstraint('agency_id', 'id', name='uq_client_agency_id'),),
    )

    op.create_table(
        'social_accounts',
        sa.Column('id', String(36), primary_key=True),
        sa.Column('agency_id', String(36), ForeignKey('agencies.id', ondelete='CASCADE'), index=True),
        sa.Column('client_id', String(36), ForeignKey('client_workspaces.id', ondelete='CASCADE'), index=True),
        sa.Column('platform', String(30)),
        sa.Column('display_name', String(160)),
        sa.Column('external_account_id', String(255), nullable=True),
        sa.Column('credential_ref', String(255), nullable=True),
        sa.Column('status', String(30), server_default='pending_oauth'),
        sa.Column('created_at', DateTime(timezone=True), server_default='now'),
        __table_args__=(
            sa.UniqueConstraint('agency_id', 'client_id', 'id', name='uq_social_agency_client_id'),
            sa.ForeignKeyConstraint(['agency_id', 'client_id'], ['client_workspaces.agency_id', 'client_workspaces.id'], name='fk_social_account_client_tenant'),
        ),
    )

    op.create_table(
        'content_items',
        sa.Column('id', String(36), primary_key=True),
        sa.Column('agency_id', String(36), ForeignKey('agencies.id', ondelete='CASCADE'), index=True),
        sa.Column('client_id', String(36), ForeignKey('client_workspaces.id', ondelete='CASCADE'), index=True),
        sa.Column('source_platform', String(30), server_default='tiktok'),
        sa.Column('source_video_id', String(255)),
        sa.Column('source_url', Text),
        sa.Column('title', Text, server_default=''),
        sa.Column('description', Text, server_default=''),
        sa.Column('media_asset_ref', String(500), nullable=True),
        sa.Column('state', String(30), server_default='discovered'),
        sa.Column('metadata_json', JSON, server_default='{}'),
        sa.Column('created_at', DateTime(timezone=True), server_default='now'),
        __table_args__=(
            sa.UniqueConstraint('agency_id', 'source_platform', 'source_video_id', name='uq_content_agency_source'),
            sa.UniqueConstraint('agency_id', 'client_id', 'id', name='uq_content_agency_client_id'),
            sa.ForeignKeyConstraint(['agency_id', 'client_id'], ['client_workspaces.agency_id', 'client_workspaces.id'], name='fk_content_client_tenant'),
        ),
    )

    op.create_table(
        'publishing_jobs',
        sa.Column('id', String(36), primary_key=True),
        sa.Column('agency_id', String(36), ForeignKey('agencies.id', ondelete='CASCADE'), index=True),
        sa.Column('client_id', String(36), ForeignKey('client_workspaces.id', ondelete='CASCADE'), index=True),
        sa.Column('content_id', String(36), ForeignKey('content_items.id', ondelete='CASCADE'), index=True),
        sa.Column('social_account_id', String(36), ForeignKey('social_accounts.id', ondelete='CASCADE'), index=True),
        sa.Column('platform', String(30)),
        sa.Column('status', String(30), server_default='queued'),
        sa.Column('scheduled_at', DateTime(timezone=True), nullable=True),
        sa.Column('idempotency_key', String(255), unique=True),
        sa.Column('attempts', sa.Integer(), server_default='0'),
        sa.Column('last_error', Text, nullable=True),
        sa.Column('external_post_id', String(255), nullable=True),
        sa.Column('created_at', DateTime(timezone=True), server_default='now'),
        Index('ix_publishing_jobs_due', 'status', 'scheduled_at'),
        __table_args__=(
            sa.ForeignKeyConstraint(['agency_id', 'client_id', 'content_id'], ['content_items.agency_id', 'content_items.client_id', 'content_items.id'], name='fk_publish_content_tenant'),
            sa.ForeignKeyConstraint(['agency_id', 'client_id', 'social_account_id'], ['social_accounts.agency_id', 'social_accounts.client_id', 'social_accounts.id'], name='fk_publish_account_tenant'),
        ),
    )

    op.create_table(
        'audit_events',
        sa.Column('id', String(36), primary_key=True),
        sa.Column('agency_id', String(36), ForeignKey('agencies.id', ondelete='CASCADE'), index=True),
        sa.Column('actor_user_id', String(36), ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('action', String(100)),
        sa.Column('resource_type', String(80)),
        sa.Column('resource_id', String(36), nullable=True),
        sa.Column('details', JSON, server_default='{}'),
        sa.Column('created_at', DateTime(timezone=True), server_default='now'),
    )


def downgrade() -> None:
    """Downgrade schema."""

    op.drop_table('audit_events')
    op.drop_table('publishing_jobs')
    op.drop_table('content_items')
    op.drop_table('social_accounts')
    op.drop_table('client_workspaces')
    op.drop_table('memberships')
    op.drop_table('users')
    op.drop_table('agencies')