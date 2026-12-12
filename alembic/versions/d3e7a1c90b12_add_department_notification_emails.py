"""add department notification emails

Revision ID: d3e7a1c90b12
Revises: aafb940ac51c
Create Date: 2026-12-12 14:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = 'd3e7a1c90b12'
down_revision: Union[str, Sequence[str], None] = 'aafb940ac51c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Department inboxes that receive case alert emails (also created at app start if missing)."""
    bind = op.get_bind()
    if sa.inspect(bind).has_table("department_notification_emails"):
        return
    op.create_table(
        'department_notification_emails',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('department_name', sa.String(), nullable=False),
        sa.Column('email', sa.String(), nullable=False),
        sa.Column('contact_name', sa.String(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.UniqueConstraint('department_name', 'email', name='uq_dept_notification_email'),
    )
    op.create_index('ix_department_notification_emails_id', 'department_notification_emails', ['id'])
    op.create_index('ix_department_notification_emails_department_name', 'department_notification_emails', ['department_name'])


def downgrade() -> None:
    op.drop_index('ix_department_notification_emails_department_name', table_name='department_notification_emails')
    op.drop_index('ix_department_notification_emails_id', table_name='department_notification_emails')
    op.drop_table('department_notification_emails')
