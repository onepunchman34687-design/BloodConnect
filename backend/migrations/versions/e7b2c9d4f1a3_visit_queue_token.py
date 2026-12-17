"""visit queue token (SmartQueue link)

Revision ID: e7b2c9d4f1a3
Revises: c4f8a1b2d3e5
Create Date: 2026-12-15 13:20:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'e7b2c9d4f1a3'
down_revision = 'c4f8a1b2d3e5'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'donation_visits',
        sa.Column('queue_token', sa.String(length=20), nullable=True),
    )


def downgrade():
    op.drop_column('donation_visits', 'queue_token')
